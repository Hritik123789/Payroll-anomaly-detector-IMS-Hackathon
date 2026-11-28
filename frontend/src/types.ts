export type Role = 'administrator' | 'manager' | 'analyst' | 'auditor' | 'approver';
export type Session = { id: string; name: string; email: string; role: Role; organization: { id: string; name: string; currency: string } };
export type Metrics = {
  total: number; valid: number; invalid: number; clean: number; flagged: number; flagged_rate: number;
  payroll: string; events: number; critical: number; severity: Record<string, number>; detectors: Record<string, number>;
  rule_counts: Record<string, number>; most_common: string | null; overpayments: string; underpayments: string;
  exposure: string; readiness: string; verified_corrections?: number; open_events?: number; workflow?: Record<string, number>;
  duplicate_estimated?: string; calculated_exposure?: string;
  processing_ms?: number;
};
export type Run = { id: string; period: string; name: string; status: string; progress: number; metrics: Partial<Metrics>; issue: string | null; created_at: string; parent_id: string | null };
export type Finding = {
  id: string; run_id: string; row_id: number; employee_id: string; department: string; title: string; kind: string;
  severity: string; score: number; amount: string | null; status: string; created_at: string;
  evidence: { message?: string; actual?: string | boolean; expected?: string | boolean; difference?: string; rule_version?: number;
    source?: string; suggestion?: string; formula?: Expression; condition?: Expression; financial_field?: string;
    percentile?: number; model_version?: string; features?: { name: string; actual: number; median: number; robust_z: number }[];
    errors?: { field: string; message: string }[]; priority?: Record<string, number>; review_note?: string; amount_quality?: string };
  row?: Record<string, string>; source_row?: number; related?: Finding[];
  hypothesis?: string; notes?: { note: string; status: string; created_at: string; confirmed_cause?: string }[];
};
export type Department = { name: string; records: number; payroll: string; exposure: string; flagged: number; critical: number; rate: number };
export type Trend = { period: string; payroll: string; flagged: number; events: number; exposure: string; invalid: number };
export type DashboardData = { run: Run | null; metrics: Metrics | null; trend: Trend[]; departments: Department[];
  recent?: Finding[]; previous?: { period: string; metrics: Partial<Metrics> } };
export type ImportPreview = {
  id: string; filename: string; sheet: string; sheets: string[]; fields: string[]; required: string[];
  headers: string[]; rows: (string | null)[][]; total: number;
  columns: { name: string; type: string; missing: number }[]; suggested_mapping: Record<string, string>;
};
export type Validation = { total: number; valid: number; invalid: number; issues: { row: number; field: string; message: string }[] };
export type Expression = { field: string } | { value: string | boolean | number | null | (string | number | boolean)[] } | { op: string; args: Expression[] };
export type Definition = {
  name: string; description: string; category: string; severity: string; condition: Expression;
  applicability: Expression | null; actual: Expression | null; expected: Expression | null; message: string;
  suggestion: string; financial_field: string | null; effective?: string | null; expires?: string | null; source?: string;
};
export type Rule = { id: string; key: string; active_version: number | null; latest_version: number; definition: Definition;
  active_definition: Definition | null; versions: { version: number; definition: Definition; created_at: string }[] };
export type Simulation = { baseline: number; proposed: number; newly_flagged: number; no_longer_flagged: number; unchanged: number;
  not_evaluated: number; potential_delta: string | null; departments: Record<string, number>; severity: string;
  rows: { row: number; employee_id: string; department: string; actual?: string; expected?: string }[] };
export type Correction = { id: string; number: string; anomaly_id: string; run_id: string; field: string; before: string;
  after: string; status: string; reason: string; requested_by: string; reviewed_by: string | null; created_at: string; review_note?: string;
  employee_id: string; finding: string };
