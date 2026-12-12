import { useMemo, useState } from "react";

import type { AccountSummary } from "@/features/accounts/schemas";
import {
  DEFAULT_ACCOUNT_SORT_MODE,
  sortAccountsForDisplay,
  type AccountSortMode,
} from "@/features/accounts/sorting";
import { useAccountQuotaDisplayStore } from "@/hooks/use-account-quota-display";

export const ALL_PLANS = "all";

export function useAccountList(accounts: AccountSummary[], activeSortMode: AccountSortMode = DEFAULT_ACCOUNT_SORT_MODE) {
  const [search, setSearch] = useState("");
  const [planFilter, setPlanFilter] = useState(ALL_PLANS);
  const [statusFilter, setStatusFilter] = useState<string>("all");
  const quotaDisplay = useAccountQuotaDisplayStore((s) => s.quotaDisplay);

  const plans = useMemo(
    () => [...new Set(accounts.map((account) => account.planType).filter(Boolean))].sort(),
    [accounts],
  );
  const selectedPlan = plans.find((plan) => `plan:${plan}` === planFilter);

  // Clear the stored choice too: a later refresh must not silently reapply it.
  if (planFilter !== ALL_PLANS && selectedPlan === undefined) {
    setPlanFilter(ALL_PLANS);
  }

  const filtered = useMemo(() => {
    const needle = search.trim().toLowerCase();
    return sortAccountsForDisplay(accounts, quotaDisplay, activeSortMode).filter((account) => {
      if (selectedPlan && account.planType !== selectedPlan) {
        return false;
      }
      if (statusFilter !== "all" && account.status !== statusFilter) {
        return false;
      }
      if (!needle) {
        return true;
      }
      return (
        account.email.toLowerCase().includes(needle) ||
        (account.alias?.toLowerCase().includes(needle) ?? false) ||
        account.displayName.toLowerCase().includes(needle) ||
        account.accountId.toLowerCase().includes(needle) ||
        account.planType.toLowerCase().includes(needle)
      );
    });
  }, [accounts, quotaDisplay, search, statusFilter, activeSortMode, selectedPlan]);

  return {
    filtered, plans, activeSortMode,
    search, setSearch, planFilter, setPlanFilter, statusFilter, setStatusFilter,
  };
}
