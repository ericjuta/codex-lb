import { beforeEach, describe, expect, it, vi } from "vitest";
import { act, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import { renderWithProviders } from "@/test/utils";
import { createDashboardOverview, createDashboardProjections } from "@/test/mocks/factories";
import { useAccountMutations } from "@/features/accounts/hooks/use-accounts";
import { useDashboard, useDashboardProjections, useDashboardRequestActivity } from "@/features/dashboard/hooks/use-dashboard";
import { useRequestLogs } from "@/features/dashboard/hooks/use-request-logs";
import { buildDashboardView } from "@/features/dashboard/utils";
import { useDashboardPreferencesStore } from "@/hooks/use-dashboard-preferences";
import { getBrowserReportsTimeZone } from "@/features/reports/date";

import { DashboardPage } from "./dashboard-page";

const { accountCardsSpy, accountListSpy, accountSummaryLineSpy } = vi.hoisted(() => ({
  accountCardsSpy: vi.fn(),
  accountListSpy: vi.fn(),
  accountSummaryLineSpy: vi.fn(),
}));

vi.mock("@/features/accounts/hooks/use-accounts", () => ({
  useAccountMutations: vi.fn(),
}));

vi.mock("@/features/dashboard/hooks/use-dashboard", () => ({
  useDashboard: vi.fn(),
  useDashboardProjections: vi.fn(),
  useDashboardRequestActivity: vi.fn(),
}));

vi.mock("@/features/reports/date", () => ({
  getBrowserReportsTimeZone: vi.fn(),
}));

vi.mock("@/features/dashboard/hooks/use-request-logs", () => ({
  useRequestLogs: vi.fn(),
}));

vi.mock("@/features/dashboard/utils", () => ({
  buildDashboardView: vi.fn(),
}));

vi.mock("@/features/dashboard/components/account-cards", () => ({
  AccountCards: ({ accounts }: { accounts: Array<{ accountId: string }> }) => {
    accountCardsSpy(accounts);
    return <div data-testid="account-cards">Cards for {accounts.length} accounts</div>;
  },
}));

vi.mock("@/features/dashboard/components/account-list", () => ({
  AccountList: ({
    accounts,
    sort,
    onSortChange,
  }: {
    accounts: Array<{ accountId: string }>;
    sort: { key: string; direction: string } | null;
    onSortChange: (sort: { key: string; direction: string }) => void;
  }) => {
    accountListSpy({ accounts, sort });
    return (
      <button
        type="button"
        data-testid="account-list"
        onClick={() => onSortChange({ key: "credits", direction: "desc" })}
      >
        List for {accounts.length} accounts
      </button>
    );
  },
}));

vi.mock("@/features/dashboard/components/account-summary-line", () => ({
  AccountSummaryLine: ({ accounts }: { accounts: Array<{ accountId: string }> }) => {
    accountSummaryLineSpy(accounts);
    return <div data-testid="account-summary-line">Summary for {accounts.length} accounts</div>;
  },
}));

vi.mock("@/features/dashboard/components/dashboard-skeleton", () => ({
  DashboardSkeleton: () => <div data-testid="dashboard-skeleton" />,
}));

vi.mock("@/features/dashboard/components/filters/overview-timeframe-select", () => ({
  OverviewTimeframeSelect: () => <div data-testid="overview-timeframe-select" />,
}));

vi.mock("@/features/dashboard/components/filters/request-filters", () => ({
  RequestFilters: () => <div data-testid="request-filters" />,
}));

vi.mock("@/features/dashboard/components/recent-requests-table", () => ({
  RecentRequestsTable: () => <div data-testid="recent-requests-table" />,
}));

vi.mock("@/features/dashboard/components/stats-grid", () => ({
  StatsGrid: () => <div data-testid="stats-grid" />,
}));

vi.mock("@/features/dashboard/components/usage-donuts", () => ({
  UsageDonuts: () => <div data-testid="usage-donuts" />,
}));

vi.mock("@/features/dashboard/components/weekly-credits-pace-card", () => ({
  WeeklyCreditsPaceCard: () => <div data-testid="weekly-credits-pace-card" />,
}));

const useAccountMutationsMock = vi.mocked(useAccountMutations);
const useDashboardMock = vi.mocked(useDashboard);
const useDashboardProjectionsMock = vi.mocked(useDashboardProjections);
const useDashboardRequestActivityMock = vi.mocked(useDashboardRequestActivity);
const getBrowserReportsTimeZoneMock = vi.mocked(getBrowserReportsTimeZone);
const useRequestLogsMock = vi.mocked(useRequestLogs);
const buildDashboardViewMock = vi.mocked(buildDashboardView);

type RequestLogsQueryOverrides = {
  data?: undefined;
  error?: Error | null;
  isFetching?: boolean;
  isLoading?: boolean;
  isPending?: boolean;
  isSuccess?: boolean;
};

describe("DashboardPage", () => {
  beforeEach(() => {
    accountCardsSpy.mockReset();
    accountListSpy.mockReset();
    accountSummaryLineSpy.mockReset();
    useAccountMutationsMock.mockReset();
    useDashboardMock.mockReset();
    useDashboardProjectionsMock.mockReset();
    useDashboardRequestActivityMock.mockReset();
    getBrowserReportsTimeZoneMock.mockReset();
    getBrowserReportsTimeZoneMock.mockReturnValue("UTC");
    useRequestLogsMock.mockReset();
    buildDashboardViewMock.mockReset();
    useDashboardPreferencesStore.setState({
      accountBurnrateEnabled: true,
      accountViewMode: "cards",
      accountListSort: null,
      dashboardDisplayMode: "weeklyPace",
      initialized: true,
    });
    useDashboardRequestActivityMock.mockReturnValue({
      data: undefined,
      error: null,
      isFetching: false,
      isPending: false,
    } as unknown as ReturnType<typeof useDashboardRequestActivity>);
  });

  function mockReadyDashboard(logsQueryOverrides: RequestLogsQueryOverrides = {}) {
    const overview = createDashboardOverview();

    useAccountMutationsMock.mockReturnValue({
      resumeMutation: { mutateAsync: vi.fn() },
      limitWarmupMutation: { mutateAsync: vi.fn() },
    } as unknown as ReturnType<typeof useAccountMutations>);
    useDashboardMock.mockReturnValue({
      data: overview,
      isFetching: false,
      error: null,
    } as ReturnType<typeof useDashboard>);
    useDashboardProjectionsMock.mockReturnValue({
      data: createDashboardProjections(),
      isFetching: false,
      error: null,
    } as ReturnType<typeof useDashboardProjections>);
    useRequestLogsMock.mockReturnValue({
      filters: {
        search: "",
        timeframe: "all",
        accountIds: [],
        apiKeyIds: [],
        modelOptions: [],
        statuses: [],
        limit: 25,
        offset: 0,
      },
      listFilters: {
        search: undefined,
        limit: 25,
        offset: 0,
        accountIds: [],
        apiKeyIds: [],
        statuses: [],
        modelOptions: [],
        since: undefined,
      },
      facetFilters: {
        since: undefined,
        accountIds: [],
        apiKeyIds: [],
        modelOptions: [],
      },
      logsQuery: {
        data: { requests: [], total: 0, hasMore: false },
        isFetching: false,
        error: null,
        isLoading: false,
        isPending: false,
        isSuccess: true,
        refetch: vi.fn(),
        ...logsQueryOverrides,
      },
      optionsQuery: {
        data: { accountIds: [], apiKeys: [], modelOptions: [], statuses: [] },
        error: null,
      },
      updateFilters: vi.fn(),
    } as unknown as ReturnType<typeof useRequestLogs>);
    buildDashboardViewMock.mockReturnValue({
      stats: [],
      weeklyCreditPace: null,
      primaryUsageItems: [],
      secondaryUsageItems: [],
      primaryTotal: 0,
      secondaryTotal: 0,
      safeLinePrimary: null,
      safeLineSecondary: null,
      requestLogs: [],
    } as ReturnType<typeof buildDashboardView>);

    return overview;
  }

  it("keeps the page-wide skeleton while overview data is unavailable", () => {
    mockReadyDashboard();
    useDashboardMock.mockReturnValue({
      data: undefined,
      isFetching: true,
      error: null,
    } as ReturnType<typeof useDashboard>);

    renderWithProviders(<DashboardPage />);

    expect(screen.getByTestId("dashboard-skeleton")).toBeInTheDocument();
    expect(screen.queryByTestId("stats-grid")).not.toBeInTheDocument();
    expect(screen.queryByRole("heading", { name: "Accounts" })).not.toBeInTheDocument();
  });

  it("renders request-log loading inside its section without hiding overview content", () => {
    mockReadyDashboard({
      data: undefined,
      error: null,
      isFetching: true,
      isLoading: true,
      isPending: true,
      isSuccess: false,
    });

    renderWithProviders(<DashboardPage />);

    expect(screen.queryByTestId("dashboard-skeleton")).not.toBeInTheDocument();
    expect(screen.getByTestId("stats-grid")).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Accounts" })).toBeInTheDocument();
    const requestLogsSection = screen.getByRole("heading", { name: "Request Logs" }).closest("section");

    expect(requestLogsSection).not.toBeNull();
    expect(within(requestLogsSection as HTMLElement).getByText("Loading...")).toBeInTheDocument();
    expect(screen.queryByTestId("request-filters")).not.toBeInTheDocument();
    expect(screen.queryByTestId("recent-requests-table")).not.toBeInTheDocument();
  });

  it("renders the account summary line in the Accounts header using overview accounts", () => {
    const overview = mockReadyDashboard();

    renderWithProviders(<DashboardPage />);

    const accountsHeader = screen.getByRole("heading", { name: "Accounts" }).parentElement;

    expect(accountsHeader).not.toBeNull();
    expect(within(accountsHeader as HTMLElement).getByTestId("account-summary-line")).toHaveTextContent(
      "Summary for 2 accounts",
    );
    expect(accountSummaryLineSpy).toHaveBeenCalledWith(overview.accounts);
  });

  it("defaults the Accounts section to card view", () => {
    const overview = mockReadyDashboard();

    renderWithProviders(<DashboardPage />);

    expect(screen.getByTestId("account-cards")).toHaveTextContent("Cards for 2 accounts");
    expect(screen.queryByTestId("account-list")).not.toBeInTheDocument();
    expect(accountCardsSpy).toHaveBeenCalledWith(overview.accounts);
    expect(screen.getByRole("radio", { name: "View accounts as cards" })).toHaveAttribute("aria-checked", "true");
  });

  it("replaces only the weekly pace slot with request activity", () => {
    mockReadyDashboard();
    useDashboardPreferencesStore.setState({ dashboardDisplayMode: "requestHeatmap" });
    useDashboardRequestActivityMock.mockReturnValue({
      data: { days: [] },
      error: null,
      isFetching: false,
      isPending: false,
    } as unknown as ReturnType<typeof useDashboardRequestActivity>);

    renderWithProviders(<DashboardPage />);

    expect(screen.getByTestId("usage-donuts").parentElement).toHaveClass("grid-cols-1", "min-w-0");
    expect(screen.getByTestId("request-activity-heatmap")).toBeInTheDocument();
    expect(screen.queryByTestId("weekly-credits-pace-card")).not.toBeInTheDocument();
    expect(useDashboardRequestActivityMock).toHaveBeenCalledWith(true, "UTC");
  });

  it("advances the heatmap calendar across UTC midnight when request counts are unchanged", () => {
    vi.useFakeTimers();
    try {
      vi.setSystemTime(new Date("2026-12-10T23:59:30Z"));
      mockReadyDashboard();
      useDashboardPreferencesStore.setState({ dashboardDisplayMode: "requestHeatmap" });
      const unchangedData = { days: [{ date: "2026-12-10", requests: 1 }] };
      let dataUpdatedAt = Date.now();
      useDashboardRequestActivityMock.mockImplementation(() => ({
        data: unchangedData,
        dataUpdatedAt,
        error: null,
        isFetching: false,
        isPending: false,
      }) as unknown as ReturnType<typeof useDashboardRequestActivity>);

      const { rerender } = renderWithProviders(<DashboardPage />);

      const cellsBefore = screen.getAllByTestId("request-activity-cell");
      expect(cellsBefore.at(-1)).toHaveAttribute("data-date", "2026-12-10");

      // Advance past UTC midnight without changing the response reference.
      act(() => {
        vi.advanceTimersByTime(31_000);
      });

      const cellsAfterMidnight = screen.getAllByTestId("request-activity-cell");
      expect(cellsAfterMidnight.at(-1)).toHaveAttribute("data-date", "2026-12-11");
      expect(
        cellsAfterMidnight.find((cell) => cell.getAttribute("data-date") === "2026-12-10"),
      ).toHaveAttribute("data-count", "1");
      expect(
        cellsAfterMidnight.find((cell) => cell.getAttribute("data-date") === "2026-12-11"),
      ).toHaveAttribute("data-count", "0");

      // Same-day poll updates dataUpdatedAt with the same data reference and keeps the Dec 11 end date.
      dataUpdatedAt = Date.now();
      rerender(<DashboardPage />);
      expect(screen.getAllByTestId("request-activity-cell").at(-1)).toHaveAttribute(
        "data-date",
        "2026-12-11",
      );
    } finally {
      vi.useRealTimers();
    }
  });

  it("switches the Accounts section to list view", async () => {
    const user = userEvent.setup();
    const overview = mockReadyDashboard();

    renderWithProviders(<DashboardPage />);

    await user.click(screen.getByRole("radio", { name: "View accounts as list" }));

    expect(screen.getByTestId("account-list")).toHaveTextContent("List for 2 accounts");
    expect(screen.queryByTestId("account-cards")).not.toBeInTheDocument();
    expect(accountListSpy).toHaveBeenCalledWith({ accounts: overview.accounts, sort: null });
    expect(useDashboardPreferencesStore.getState().accountViewMode).toBe("list");
  });

  it("passes persisted account list sort through and updates it from the list", async () => {
    const user = userEvent.setup();
    const overview = mockReadyDashboard();
    useDashboardPreferencesStore.setState({
      accountBurnrateEnabled: true,
      accountViewMode: "list",
      accountListSort: { key: "quota", direction: "asc" },
      initialized: true,
    });

    renderWithProviders(<DashboardPage />);

    expect(screen.getByTestId("account-list")).toHaveTextContent("List for 2 accounts");
    expect(accountListSpy).toHaveBeenCalledWith({
      accounts: overview.accounts,
      sort: { key: "quota", direction: "asc" },
    });

    await user.click(screen.getByTestId("account-list"));

    expect(useDashboardPreferencesStore.getState().accountListSort).toEqual({ key: "credits", direction: "desc" });
  });
});
