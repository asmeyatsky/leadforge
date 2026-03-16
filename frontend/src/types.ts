/** TypeScript interfaces matching the LeadForge API DTOs. */

export interface AccountDTO {
  id: string;
  name: string;
  domain: string;
  linkedin_url: string;
  industry: string;
  employee_count: number;
  campaign_id: string;
}

export interface ContactDTO {
  id: string;
  account_id: string;
  first_name: string;
  last_name: string;
  email: string;
  linkedin_url: string;
  title: string;
  seniority: Seniority;
  department: Department;
  source: ContactSource;
  confidence_score: number;
  discovered_at: string;
  data_freshness_days: number;
}

export interface CampaignDTO {
  id: string;
  name: string;
  account_ids: string[];
  target_seniority: Seniority[];
  target_departments: Department[];
  status: CampaignStatus;
  created_at: string;
}

export interface CampaignStatusResponse {
  campaign: CampaignDTO;
  total_accounts: number;
  total_contacts: number;
  contacts_by_seniority: Record<string, number>;
  contacts_by_department: Record<string, number>;
  pipeline_step: string | null;
  last_run_at: string | null;
}

export interface CreateCampaignRequest {
  name: string;
  target_seniority: Seniority[];
  target_departments: Department[];
}

export type CampaignStatus = "CREATED" | "RUNNING" | "COMPLETED" | "FAILED";

export type Seniority = "C_SUITE" | "VP" | "DIRECTOR" | "MANAGER" | "IC";

export type Department = "ENGINEERING" | "IT" | "FINANCE" | "PROCUREMENT";

export type ContactSource = "ZOOMINFO" | "SALES_NAV" | "ENRICHED";

export interface AccountCoverage {
  account: AccountDTO;
  total_contacts: number;
  contacts_by_seniority: Record<string, number>;
  contacts_by_department: Record<string, number>;
}
