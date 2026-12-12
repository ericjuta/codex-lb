"""Push-based Codex continuation fold for the downstream WebSocket transport.

The HTTP path folds continuation rounds with the pull-based
``fold_responses_stream_with_codex_continuation`` engine. The WebSocket relay
cannot hand over its read loop (it owns upstream reconnect / failover / retry),
so this module ports the engine's per-round state machine to a **push** model:
the relay feeds one upstream event at a time via :meth:`process_event`, and the
fold returns the downstream events to emit plus, when a round truncates on the
``518*n - 2`` fingerprint, the continuation request body to resend upstream.

"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Any

from app.core.clients.codex_continuation import (
    UNKNOWN_LABEL,
    CodexContinuationConfig,
    _agent_usage,
    _BufferedOutput,
    _event_type,
    _find_buffer,
    _flush_entry,
    _has_buffered_client_tool_calls,
    _input_items,
    _int_value,
    _item_payload,
    _reconstruct_terminal,
    _record_continuation_decision,
    _record_continuation_reasoning_tokens,
    _response_payload,
    _response_usage,
    _Seq,
    _stopped_reason,
    _sum_usage,
    continuation_effort_label,
)
from app.core.clients.codex_truncation import (
    build_round_payload,
    commentary_message,
    reasoning_tokens,
    should_continue,
    tier_n,
)

logger = logging.getLogger(__name__)

_TERMINAL_EVENT_TYPES = frozenset({"response.completed", "response.failed", "response.incomplete"})


@dataclass(slots=True)
class _FoldOutcome:
    """Result of feeding one upstream event to the fold.

    ``downstream`` are the (rewritten) events to send to the client now.
    ``continuation_request`` is a Responses request body to resend upstream as a
    hidden continuation round (``None`` unless a truncated round is being
    continued). ``terminal_event`` is set only on the final reconstructed
    terminal; the relay finalizes/settles with it (it carries
    ``metadata.proxy_billed_usage``).
    """

    downstream: list[dict[str, Any]] = field(default_factory=list)
    continuation_request: dict[str, Any] | None = None
    terminal_event: dict[str, Any] | None = None
    billed_usage: dict[str, Any] | None = None


def _align_fold_downstream_sequences(
    downstream_events: list[dict[str, Any]],
    upstream_sequence_number: object,
) -> None:
    """Align fold sequences to a higher upstream number without regressing.

    The fold rewrites ``sequence_number`` onto a monotonic counter so one
    client-visible response can span hidden continuation rounds. A positive
    offset is intra-round drift, not only prewarm: buffered non-reasoning
    items emit nothing while upstream keeps counting, so the next reasoning
    event has ``u > d``. Applying that offset without absorbing it into
    ``_Seq`` leaves the counter behind the client watermark; a later hidden
    round that restarts at 0 then emits the stale counter (OMP:
    ``sequence_number 18 regressed below 24``). A negative offset is a
    hidden-round restart at 0 and must not rewind the fold counter.

    The offset is applied only to this batch. The fold must absorb the
    resulting numbers back into ``_Seq``.
    """
    if not downstream_events:
        return
    if not isinstance(upstream_sequence_number, int) or isinstance(upstream_sequence_number, bool):
        return
    first_downstream_sequence = downstream_events[0].get("sequence_number")
    if not isinstance(first_downstream_sequence, int) or isinstance(first_downstream_sequence, bool):
        return
    sequence_offset = upstream_sequence_number - first_downstream_sequence
    if sequence_offset <= 0:
        return
    for downstream_event in downstream_events:
        downstream_sequence = downstream_event.get("sequence_number")
        if isinstance(downstream_sequence, int) and not isinstance(downstream_sequence, bool):
            downstream_event["sequence_number"] = downstream_sequence + sequence_offset


class _WebSocketContinuationFold:
    """Per-request push-based continuation fold state machine."""

    def __init__(
        self,
        config: CodexContinuationConfig,
        base_body: dict[str, Any],
        *,
        client_label: str = UNKNOWN_LABEL,
    ) -> None:
        self._config = config
        self._base_body = base_body
        self._client_label = client_label
        self._effort_label = continuation_effort_label(base_body)
        self._original_input = _input_items(base_body.get("input"))
        self._seq = _Seq()
        self._downstream_output_index = 0
        self._round_number = 0
        self._base_response: dict[str, Any] | None = None
        self._final_output: list[dict[str, Any]] = []
        self._total_usage: dict[str, Any] = {}
        self._first_usage: dict[str, Any] | None = None
        self._replay_tail: list[Any] = []
        self._rounds_info: list[dict[str, Any]] = []
        self._begin_round()

    @property
    def created_response_id(self) -> str | None:
        """Client-visible response id captured from round 1's ``response.created``."""
        if self._base_response is None:
            return None
        response_id = self._base_response.get("id")
        if isinstance(response_id, str) and response_id.strip():
            return response_id.strip()
        return None

    @property
    def has_hidden_round(self) -> bool:
        return self._round_number > 1

    def _begin_round(self) -> None:
        self._round_number += 1
        self._output_index_map: dict[Any, int] = {}
        self._item_kind: dict[Any, str] = {}
        self._answer_committed = False
        self._buffered_outputs: list[_BufferedOutput] = []
        self._round_reasoning: list[dict[str, Any]] = []

    def _assign_sequence(self, event: dict[str, Any]) -> None:
        raw_sequence = event.get("sequence_number")
        floor = raw_sequence if isinstance(raw_sequence, int) and not isinstance(raw_sequence, bool) else None
        event["sequence_number"] = self._seq.next(floor=floor)

    def absorb_downstream_sequences(self, downstream_events: list[dict[str, Any]]) -> None:
        """Advance the fold counter past sequences already sent downstream."""
        for downstream_event in downstream_events:
            self._seq.absorb(downstream_event.get("sequence_number"))

    def align_downstream_sequences(
        self,
        downstream_events: list[dict[str, Any]],
        upstream_sequence_number: object,
    ) -> None:
        """Apply the batch offset, then keep ``_Seq`` at the emitted watermark."""
        _align_fold_downstream_sequences(downstream_events, upstream_sequence_number)
        self.absorb_downstream_sequences(downstream_events)

    def process_event(self, event: dict[str, Any]) -> _FoldOutcome:
        event_type = _event_type(event)

        if event_type in {"response.created", "response.in_progress"}:
            if self._round_number == 1:
                if event_type == "response.created":
                    self._base_response = _response_payload(event)
                self._assign_sequence(event)
                return _FoldOutcome(downstream=[event])
            # Hidden continuation rounds do not re-emit response.created.
            return _FoldOutcome()

        if event_type in _TERMINAL_EVENT_TYPES:
            return self._on_terminal(event)

        upstream_output_index = event.get("output_index")
        if event_type == "response.output_item.added":
            item = _item_payload(event)
            # Once delivered, an answer cannot be withdrawn for a hidden replay.
            stream_answer = (
                item.get("type") == "message"
                and item.get("role") == "assistant"
                and not self._buffered_outputs
                and (self._round_number > self._config.max_continue or "reasoning" not in self._item_kind.values())
            )
            if stream_answer or item.get("type") == "reasoning":
                self._answer_committed |= stream_answer
                self._item_kind[upstream_output_index] = "answer" if stream_answer else "reasoning"
                self._output_index_map[upstream_output_index] = self._downstream_output_index
                event["output_index"] = self._downstream_output_index
                self._downstream_output_index += 1
                self._assign_sequence(event)
                return _FoldOutcome(downstream=[event])
            self._item_kind[upstream_output_index] = "buffered"
            self._buffered_outputs.append(
                _BufferedOutput(
                    upstream_output_index=upstream_output_index,
                    item_type=item.get("type") if isinstance(item.get("type"), str) else None,
                    events=[event],
                    item=item,
                )
            )
            return _FoldOutcome()

        kind = self._item_kind.get(upstream_output_index)
        if kind in {"reasoning", "answer"}:
            if upstream_output_index in self._output_index_map:
                event["output_index"] = self._output_index_map[upstream_output_index]
            self._assign_sequence(event)
            if event_type == "response.output_item.done":
                completed_item = _item_payload(event)
                if kind == "reasoning":
                    self._round_reasoning.append(completed_item)
                self._final_output.append(completed_item)
            return _FoldOutcome(downstream=[event])
        if kind == "buffered":
            entry = _find_buffer(self._buffered_outputs, upstream_output_index)
            if entry is not None:
                entry.events.append(event)
                if event_type == "response.output_item.done":
                    entry.item = _item_payload(event) or entry.item
            return _FoldOutcome()

        self._assign_sequence(event)
        return _FoldOutcome(downstream=[event])

    def _on_terminal(self, terminal: dict[str, Any]) -> _FoldOutcome:
        usage = _response_usage(terminal)
        _sum_usage(self._total_usage, usage)
        if self._round_number == 1:
            self._first_usage = usage

        round_reasoning_tokens = reasoning_tokens(usage)
        truncation_tier = tier_n(round_reasoning_tokens, self._config.truncation_step)
        self._rounds_info.append(
            {"round": self._round_number, "reasoning_tokens": round_reasoning_tokens, "n": truncation_tier}
        )
        has_encrypted_content = bool(self._round_reasoning and self._round_reasoning[-1].get("encrypted_content"))
        within_output_cap = self._config.max_total_output_tokens == 0 or (
            _int_value(self._total_usage.get("output_tokens")) < self._config.max_total_output_tokens
        )
        should_continue_round = (
            self._config.enabled
            and _event_type(terminal) == "response.completed"
            and should_continue(
                round_reasoning_tokens,
                min_n=self._config.min_n,
                max_n=self._config.max_n,
                step=self._config.truncation_step,
            )
            and has_encrypted_content
            and self._round_number <= self._config.max_continue
            and within_output_cap
        )
        base_anchor_value = self._base_body.get("previous_response_id")
        chained_anchor = (
            base_anchor_value.strip() if isinstance(base_anchor_value, str) and base_anchor_value.strip() else None
        )
        round_anchor = None
        fold_stop_reason = None
        # A truncated round that emitted a client-answered tool call is never
        # continued past, in either anchor mode. Chained: hidden rounds chain
        # off the just-completed round's own response id (see below), so the
        # call would sit unanswered in that anchored context and the upstream
        # rejects the round ("No tool output found for function call ...").
        # Anchorless: the full-history replay would silently discard the
        # delivered-worthy call and re-think, risking a duplicate side-effect
        # call with a fresh call_id. Stop the fold and deliver the calls.
        if should_continue_round and _has_buffered_client_tool_calls(self._buffered_outputs):
            should_continue_round = False
            fold_stop_reason = "buffered_tool_calls"
        if should_continue_round and self._answer_committed:
            should_continue_round = False
            fold_stop_reason = "answer_committed"
        if should_continue_round and chained_anchor is not None:
            terminal_id = _response_payload(terminal).get("id")
            round_anchor = terminal_id.strip() if isinstance(terminal_id, str) and terminal_id.strip() else None
            if round_anchor is None:
                should_continue_round = False
                fold_stop_reason = "missing_round_anchor"
        stopped_reason = fold_stop_reason or _stopped_reason(
            should_continue_round=should_continue_round,
            reasoning_token_count=round_reasoning_tokens,
            has_encrypted_content=has_encrypted_content,
            round_number=self._round_number,
            within_output_cap=within_output_cap,
            config=self._config,
        )

        if truncation_tier is not None:
            # Only log turns that hit the truncation fingerprint (the cases where
            # continuation does or deliberately does not fire); non-truncated
            # turns are the uninteresting common path.
            decision_label = "continue" if should_continue_round else (stopped_reason or "stop")
            if decision_label == "answer_committed":
                decision_label = "stop"
            logger.info(
                "codex_continuation_ws round=%s reasoning_tokens=%s tier=%s has_encrypted=%s decision=%s"
                " client=%s effort=%s",
                self._round_number,
                round_reasoning_tokens,
                truncation_tier,
                has_encrypted_content,
                decision_label,
                self._client_label,
                self._effort_label,
            )
            _record_continuation_decision(
                transport="websocket",
                decision=decision_label,
                tier=truncation_tier,
                client_label=self._client_label,
                effort_label=self._effort_label,
            )
            _record_continuation_reasoning_tokens(
                transport="websocket",
                decision=decision_label,
                should_continue_round=should_continue_round,
                reasoning_token_count=round_reasoning_tokens,
                client_label=self._client_label,
                effort_label=self._effort_label,
            )

        if should_continue_round:
            marker = commentary_message(self._config.marker_text)
            self._replay_tail.extend([*self._round_reasoning, marker])
            if chained_anchor is not None:
                # Chained turn: its incremental input resolves only against an
                # anchor, but the upstream invalidates an anchor once a response
                # has chained off it (the visible round consumed it — re-using
                # it yields "previous response not found/stale"). Hidden rounds
                # therefore chain off the just-completed round's own response
                # id; the accumulated context lives server-side, so only the
                # round's reasoning and the continuation marker are replayed.
                next_payload = build_round_payload(
                    {**self._base_body, "previous_response_id": round_anchor},
                    input_items=[*self._round_reasoning, marker],
                    force_include_encrypted=self._config.force_include_encrypted,
                    drop_previous_response_id=False,
                )
            else:
                # Full-history turn: replay the original input plus the
                # accumulated reasoning tail as a fresh anchorless request.
                next_payload = build_round_payload(
                    self._base_body,
                    input_items=[*self._original_input, *self._replay_tail],
                    force_include_encrypted=self._config.force_include_encrypted,
                    drop_previous_response_id=True,
                )
            self._begin_round()
            return _FoldOutcome(continuation_request=next_payload)

        downstream: list[dict[str, Any]] = []
        for entry in self._buffered_outputs:
            for event in _flush_entry(entry, self._downstream_output_index, self._seq, self._config):
                downstream.append(event)
            self._downstream_output_index += 1
            self._final_output.append(entry.item)

        terminal_event = _reconstruct_terminal(
            terminal,
            self._base_response,
            self._final_output,
            _agent_usage(self._first_usage, self._total_usage, usage, flushed_final=True),
            self._seq.next(),
            self._rounds_info,
            stopped_reason,
            self._total_usage,
        )
        downstream.append(terminal_event)
        return _FoldOutcome(
            downstream=downstream,
            terminal_event=terminal_event,
            billed_usage=dict(self._total_usage),
        )
