import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { MemoryRouter } from "react-router-dom";

import { AccountsPage } from "@/features/accounts/components/accounts-page";
import { useAccountQuotaDisplayStore } from "@/hooks/use-account-quota-display";
import type { AccountSummary } from "@/features/accounts/schemas";

vi.mock("@/features/accounts/hooks/use-accounts", () => ({
  useAccounts: vi.fn(),
  useAccountTrends: vi.fn(() => ({ data: null })),
  useAccountUsageResetCredits: vi.fn(() => ({
    data: { rateLimitResetCredits: { availableCount: 3 } },
    isFetching: false,
    error: null,
  })),
}));

vi.mock("@/features/accounts/hooks/use-oauth", () => ({
  useOauth: vi.fn(() => ({
    state: {
      status: "idle",
      method: null,
      authorizationUrl: null,
      callbackUrl: null,
      verificationUrl: null,
      userCode: null,
      deviceAuthId: null,
      intervalSeconds: null,
      expiresInSeconds: null,
      errorMessage: null,
    },
    start: vi.fn(),
    complete: vi.fn(),
    manualCallback: vi.fn(),
    reset: vi.fn(),
  })),
}));

vi.mock("@/features/settings/hooks/use-settings", () => ({
  useUpstreamProxyAdmin: vi.fn(() => ({
    upstreamProxyQuery: { data: null, error: null },
    accountBindingMutation: {
      isPending: false,
      error: null,
      mutateAsync: vi.fn(),
    },
  })),
}));

const { useAccounts } = await import("@/features/accounts/hooks/use-accounts");
const mockedUseAccounts = useAccounts as unknown as ReturnType<typeof vi.fn>;

function idleMutation() {
  return {
    isPending: false,
    error: null,
    mutateAsync: vi.fn(),
  };
}

function account(overrides: Partial<AccountSummary>): AccountSummary {
  return {
    accountId: "acc-default",
    email: "default@example.com",
    displayName: "Default",
    planType: "plus",
    status: "active",
    additionalQuotas: [],
    limitWarmupEnabled: false,
    ...overrides,
  };
}

function mockAccountsQuery(data: AccountSummary[]) {
  mockedUseAccounts.mockReturnValue({
    accountsQuery: { data, error: null, refetch: vi.fn() },
    importMutation: idleMutation(),
    pauseMutation: idleMutation(),
    resumeMutation: idleMutation(),
    probeMutation: idleMutation(),
    usageResetMutation: idleMutation(),
    deleteMutation: idleMutation(),
    exportAuthMutation: idleMutation(),
    setAliasMutation: idleMutation(),
    limitWarmupMutation: idleMutation(),
    routingPolicyMutation: idleMutation(),
    updateMutation: idleMutation(),
  } as unknown as ReturnType<typeof useAccounts>);
}

describe("AccountsPage", () => {
  beforeEach(() => {
    useAccountQuotaDisplayStore.setState({ quotaDisplay: "weekly" });
    vi.spyOn(Date, "now").mockReturnValue(
      new Date("2026-01-01T12:00:00.000Z").getTime(),
    );
  });

  afterEach(() => {
    localStorage.removeItem("codex-lb-account-sort");
    vi.restoreAllMocks();
  });

  it("combines the plan filter with status and search", async () => {
    const user = userEvent.setup();
    mockAccountsQuery([
      account({ accountId: "plus-active", displayName: "Plus Active" }),
      account({ accountId: "plus-paused", displayName: "Plus Paused", status: "paused" }),
      account({ accountId: "free-active", displayName: "Free Active", planType: "free" }),
    ]);
    render(<MemoryRouter initialEntries={["/?selected=free-active"]}><AccountsPage /></MemoryRouter>);
    expect(screen.getByRole("heading", { name: "Free Active" })).toBeInTheDocument();
    const list = within(screen.getByTestId("account-list-scroll-region"));

    await user.click(screen.getByRole("combobox", { name: "Filter accounts by plan" }));
    await user.click(screen.getByRole("option", { name: "Plus" }));
    await user.click(screen.getByRole("combobox", { name: "Filter accounts by status" }));
    expect(screen.getByRole("option", { name: /reauth required/i })).toBeInTheDocument();
    await user.click(screen.getByRole("option", { name: "Active" }));

    expect(screen.getByRole("heading", { name: "Plus Active" })).toBeInTheDocument();
    expect(list.getByText("Plus Active")).toBeInTheDocument();
    expect(list.queryByText("Plus Paused")).not.toBeInTheDocument();
    expect(list.queryByText("Free Active")).not.toBeInTheDocument();
    await user.type(screen.getByPlaceholderText("Search accounts..."), "free");
    expect(list.getByText("No matching accounts")).toBeInTheDocument();
    expect(screen.queryByRole("heading", { name: "Plus Active" })).not.toBeInTheDocument();
    await user.click(screen.getByRole("combobox", { name: "Filter accounts by plan" }));
    await user.click(screen.getByRole("option", { name: "All plans" }));
    expect(screen.getByRole("heading", { name: "Free Active" })).toBeInTheDocument();
  });

  it("clears a vanished plan instead of silently filtering again when it returns", async () => {
    const user = userEvent.setup();
    const plus = account({ accountId: "plus", displayName: "Plus Account" });
    const pro = account({ accountId: "pro", displayName: "Pro Account", planType: "pro" });
    const page = () => <MemoryRouter initialEntries={["/?selected=pro"]}><AccountsPage /></MemoryRouter>;
    mockAccountsQuery([plus, pro]);
    const { rerender } = render(page());
    const filter = () => screen.getByRole("combobox", { name: "Filter accounts by plan" });
    await user.click(filter());
    await user.click(screen.getByRole("option", { name: "Plus" }));
    expect(screen.getByRole("heading", { name: "Plus Account" })).toBeInTheDocument();

    mockAccountsQuery([pro]);
    rerender(page());
    expect(filter()).toHaveTextContent("All plans");
    expect(screen.getByRole("heading", { name: "Pro Account" })).toBeInTheDocument();

    mockAccountsQuery([plus, pro]);
    rerender(page());
    expect(filter()).toHaveTextContent("All plans");
    expect(screen.getByRole("heading", { name: "Pro Account" })).toBeInTheDocument();
    const list = within(screen.getByTestId("account-list-scroll-region"));
    expect(list.getByText("Plus Account")).toBeInTheDocument();
    expect(list.getByText("Pro Account")).toBeInTheDocument();
  });

  it("falls back to the fork default for an unsupported stored sort", () => {
    localStorage.setItem("codex-lb-account-sort", "removed_sort");
    mockAccountsQuery([account({})]);
    render(<MemoryRouter><AccountsPage /></MemoryRouter>);
    expect(screen.getByRole("combobox", { name: "Sort accounts" })).toHaveTextContent("Most reset credits");
  });

  it("restores the selected sort when the page is remounted", async () => {
    const user = userEvent.setup();
    mockAccountsQuery([
      account({ accountId: "alpha", displayName: "Alpha" }),
      account({ accountId: "zulu", displayName: "Zulu" }),
    ]);
    const page = render(<MemoryRouter><AccountsPage /></MemoryRouter>);
    await user.click(screen.getByRole("combobox", { name: "Sort accounts" }));
    await user.click(screen.getByRole("option", { name: "Name (Z-A)" }));
    page.unmount();

    render(<MemoryRouter><AccountsPage /></MemoryRouter>);

    expect(screen.getByRole("combobox", { name: "Sort accounts" })).toHaveTextContent("Name (Z-A)");
    const list = within(screen.getByTestId("account-list-scroll-region"));
    expect(list.getAllByText(/^(Alpha|Zulu)$/).map((element) => element.textContent)).toEqual(["Zulu", "Alpha"]);
  });

  it("defaults the selected account to the first account after display sorting", () => {
    mockedUseAccounts.mockReturnValue({
      accountsQuery: {
        data: [
          account({
            accountId: "acc-api-first",
            email: "api-first@example.com",
            displayName: "API First",
            resetAtSecondary: "2026-01-01T13:00:00.000Z",
            windowMinutesSecondary: 10_080,
          }),
          account({
            accountId: "acc-visible-first",
            email: "visible-first@example.com",
            displayName: "Visible First",
            resetAtSecondary: "2026-01-01T12:10:00.000Z",
            windowMinutesSecondary: 10_080,
          }),
        ],
        error: null,
        refetch: vi.fn(),
      },
      importMutation: idleMutation(),
      pauseMutation: idleMutation(),
      resumeMutation: idleMutation(),
      probeMutation: idleMutation(),
      usageResetMutation: idleMutation(),
      deleteMutation: idleMutation(),
      exportAuthMutation: idleMutation(),
      setAliasMutation: idleMutation(),
      limitWarmupMutation: idleMutation(),
      routingPolicyMutation: idleMutation(),
      updateMutation: idleMutation(),
    } as unknown as ReturnType<typeof useAccounts>);

    render(
      <MemoryRouter>
        <AccountsPage />
      </MemoryRouter>,
    );

    expect(
      screen
        .getAllByText(/^(Visible First|API First)$/)
        .map((el) => el.textContent),
    ).toEqual(["Visible First", "API First", "Visible First"]);
    expect(
      screen.getByRole("heading", { name: "Visible First" }),
    ).toBeInTheDocument();
  });

  it("renders account panels with mobile-first responsive containment", () => {
    mockedUseAccounts.mockReturnValue({
      accountsQuery: {
        data: [
          account({
            accountId: "acc-long",
            email: "very.long.account.identity.for.mobile@example-enterprise-workspace.invalid",
            displayName: "very.long.account.identity.for.mobile@example-enterprise-workspace.invalid",
          }),
        ],
        error: null,
        refetch: vi.fn(),
      },
      importMutation: idleMutation(),
      pauseMutation: idleMutation(),
      resumeMutation: idleMutation(),
      probeMutation: idleMutation(),
      usageResetMutation: idleMutation(),
      deleteMutation: idleMutation(),
      exportAuthMutation: idleMutation(),
      setAliasMutation: idleMutation(),
      limitWarmupMutation: idleMutation(),
      routingPolicyMutation: idleMutation(),
      updateMutation: idleMutation(),
    } as unknown as ReturnType<typeof useAccounts>);

    render(
      <MemoryRouter>
        <AccountsPage />
      </MemoryRouter>,
    );

    expect(screen.getByTestId("accounts-layout")).toHaveClass(
      "grid-cols-1",
      "min-w-0",
      "lg:grid-cols-[minmax(18rem,22rem)_minmax(0,1fr)]",
    );
    expect(screen.getByTestId("accounts-list-panel")).toHaveClass("min-w-0");
    expect(screen.getByRole("heading", { name: /very\.long\.account/i })).toHaveClass(
      "min-w-0",
      "truncate",
    );
  });

  it("confirms before resetting selected account usage", async () => {
    const user = userEvent.setup();
    const resetUsage = vi.fn().mockResolvedValue({
      status: "reset",
      accountId: "acc-reset",
      code: "reset",
      windowsReset: 2,
      usageWritten: true,
      primaryUsedPercentBefore: 100,
      primaryUsedPercentAfter: 2,
      secondaryUsedPercentBefore: 80,
      secondaryUsedPercentAfter: 0,
      accountStatusBefore: "rate_limited",
      accountStatusAfter: "active",
    });

    mockedUseAccounts.mockReturnValue({
      accountsQuery: {
        data: [
          account({
            accountId: "acc-reset",
            email: "reset@example.com",
            displayName: "Resettable",
            resetAtSecondary: "2026-01-01T13:00:00.000Z",
            windowMinutesSecondary: 10_080,
          }),
        ],
        error: null,
        refetch: vi.fn(),
      },
      importMutation: idleMutation(),
      pauseMutation: idleMutation(),
      resumeMutation: idleMutation(),
      probeMutation: idleMutation(),
      usageResetMutation: {
        isPending: false,
        error: null,
        mutateAsync: resetUsage,
      },
      deleteMutation: idleMutation(),
      exportAuthMutation: idleMutation(),
      setAliasMutation: idleMutation(),
      limitWarmupMutation: idleMutation(),
      routingPolicyMutation: idleMutation(),
      updateMutation: idleMutation(),
    } as unknown as ReturnType<typeof useAccounts>);

    render(
      <MemoryRouter>
        <AccountsPage />
      </MemoryRouter>,
    );

    await user.click(screen.getByRole("button", { name: "Reset usage" }));

    const dialog = await screen.findByRole("alertdialog", { name: "Reset usage" });
    expect(resetUsage).not.toHaveBeenCalled();

    await user.click(within(dialog).getByRole("button", { name: "Reset" }));

    await waitFor(() => {
      expect(resetUsage).toHaveBeenCalledWith({ accountId: "acc-reset" });
    });
  });

  it("keeps force probe as an immediate action", async () => {
    const user = userEvent.setup();
    const probe = vi.fn().mockResolvedValue({
      status: "probed",
      accountId: "acc-probe",
      probeStatusCode: 200,
      primaryUsedPercentBefore: 10,
      primaryUsedPercentAfter: 9,
      secondaryUsedPercentBefore: 20,
      secondaryUsedPercentAfter: 19,
      accountStatusBefore: "active",
      accountStatusAfter: "active",
    });

    mockedUseAccounts.mockReturnValue({
      accountsQuery: {
        data: [
          account({
            accountId: "acc-probe",
            email: "probe@example.com",
            displayName: "Probe account",
            resetAtSecondary: "2026-01-01T13:00:00.000Z",
            windowMinutesSecondary: 10_080,
          }),
        ],
        error: null,
        refetch: vi.fn(),
      },
      importMutation: idleMutation(),
      pauseMutation: idleMutation(),
      resumeMutation: idleMutation(),
      probeMutation: {
        isPending: false,
        error: null,
        mutateAsync: probe,
      },
      usageResetMutation: idleMutation(),
      deleteMutation: idleMutation(),
      exportAuthMutation: idleMutation(),
      setAliasMutation: idleMutation(),
      limitWarmupMutation: idleMutation(),
      routingPolicyMutation: idleMutation(),
      updateMutation: idleMutation(),
    } as unknown as ReturnType<typeof useAccounts>);

    render(
      <MemoryRouter>
        <AccountsPage />
      </MemoryRouter>,
    );

    await user.click(screen.getByRole("button", { name: "Force probe" }));

    expect(probe).toHaveBeenCalledWith({ accountId: "acc-probe" });
    expect(screen.queryByRole("alertdialog", { name: "Reset usage" })).not.toBeInTheDocument();
  });
});
