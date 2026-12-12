import { useTranslation } from "react-i18next";
import { ChevronDown, ChevronUp, Plus, Search } from "lucide-react";
import { useState } from "react";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { AccountListItem } from "@/features/accounts/components/account-list-item";
import { AddAccountDialog } from "@/features/accounts/components/add-account-dialog";
import { WindowsOauthHelp } from "@/features/accounts/components/windows-oauth-help";
import { ALL_PLANS, type useAccountList } from "@/features/accounts/hooks/use-account-list";
import { ACCOUNT_SORT_OPTIONS, type AccountSortMode } from "@/features/accounts/sorting";
import { formatSlug } from "@/utils/formatters";

const STATUS_FILTER_OPTIONS = ["all", "active", "paused", "rate_limited", "quota_exceeded", "reauth_required", "deactivated"];

export type AccountListProps = {
  list: ReturnType<typeof useAccountList>;
  selectedAccountId: string | null;
  onSelect: (accountId: string) => void;
  onOpenImport: () => void;
  onOpenOauth: () => void;
  onSortModeChange?: (sortMode: AccountSortMode) => void;
  readOnly?: boolean;
};

export function AccountList({
  list,
  selectedAccountId,
  onSelect,
  onOpenImport,
  onOpenOauth,
  onSortModeChange,
  readOnly = false,
}: AccountListProps) {
  const { t } = useTranslation();
  const [helpOpen, setHelpOpen] = useState(false);
  const [chooserOpen, setChooserOpen] = useState(false);
  const {
    filtered, plans, activeSortMode,
    search, setSearch, planFilter, setPlanFilter, statusFilter, setStatusFilter,
  } = list;

  return (
    <div className="min-w-0 space-y-3">
      <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
        <div className="relative min-w-0">
          <Search className="pointer-events-none absolute top-1/2 left-2.5 h-3.5 w-3.5 -translate-y-1/2 text-muted-foreground/60" aria-hidden />
          <Input
            placeholder="Search accounts..."
            value={search}
            onChange={(event) => setSearch(event.target.value)}
            className="h-8 pl-8"
          />
        </div>
        <Select value={planFilter} onValueChange={setPlanFilter}>
          <SelectTrigger size="sm" className="w-full min-w-0" aria-label={t("accounts.list.planFilterAria")}>
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            <SelectItem value={ALL_PLANS}>{t("accounts.list.allPlans")}</SelectItem>
            {plans.map((plan) => (
              <SelectItem key={plan} value={`plan:${plan}`}>{formatSlug(plan)}</SelectItem>
            ))}
          </SelectContent>
        </Select>
        <Select value={statusFilter} onValueChange={setStatusFilter}>
          <SelectTrigger
            size="sm"
            className="w-full min-w-0"
            aria-label="Filter accounts by status"
          >
            <SelectValue placeholder="Status" />
          </SelectTrigger>
          <SelectContent>
            {STATUS_FILTER_OPTIONS.map((option) => (
              <SelectItem key={option} value={option}>
                {option === "all" ? "All statuses" : formatSlug(option)}
              </SelectItem>
            ))}
          </SelectContent>
        </Select>
        <Select
          value={activeSortMode}
          onValueChange={(nextMode) => onSortModeChange?.(nextMode as AccountSortMode)}
        >
          <SelectTrigger
            size="sm"
            className="w-full min-w-0"
            aria-label="Sort accounts"
          >
            <SelectValue placeholder="Sort accounts" />
          </SelectTrigger>
          <SelectContent>
            {ACCOUNT_SORT_OPTIONS.map((option) => (
              <SelectItem key={option.value} value={option.value}>
                {option.label}
              </SelectItem>
            ))}
          </SelectContent>
        </Select>
      </div>

      <div className="flex flex-wrap items-center justify-between gap-3">
        <Button
          type="button"
          variant="link"
          size="sm"
          className="h-auto px-0 text-xs"
          onClick={() => setHelpOpen((current) => !current)}
        >
          Need help?
          {helpOpen ? <ChevronUp className="h-3.5 w-3.5" /> : <ChevronDown className="h-3.5 w-3.5" />}
        </Button>
        <Button
          type="button"
          size="sm"
          className="gap-1.5"
          disabled={readOnly}
          onClick={() => setChooserOpen(true)}
        >
          <Plus className="h-3.5 w-3.5" />
          Add account
        </Button>
      </div>

      {helpOpen ? <WindowsOauthHelp /> : null}

      <div
        className="max-h-[min(32rem,calc(100dvh-16rem))] space-y-1 overflow-y-auto p-1"
        data-testid="account-list-scroll-region"
      >
        {filtered.length === 0 ? (
          <div className="flex flex-col items-center gap-2 rounded-lg border border-dashed p-6 text-center">
            <p className="text-sm font-medium text-muted-foreground">No matching accounts</p>
            <p className="text-xs text-muted-foreground/70">Try adjusting your filters.</p>
          </div>
        ) : (
          filtered.map((account) => (
            <AccountListItem
              key={account.accountId}
              account={account}
              selected={account.accountId === selectedAccountId}
              showAccountId={account.isEmailDuplicate === true}
              onSelect={onSelect}
            />
          ))
        )}
      </div>

      <AddAccountDialog
        open={chooserOpen}
        onOpenChange={setChooserOpen}
        onImport={onOpenImport}
        onAddAccount={onOpenOauth}
      />
    </div>
  );
}
