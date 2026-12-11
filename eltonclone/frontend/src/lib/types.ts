export type FormField = {
  key: string;
  label: string;
  type: 'text' | 'password' | 'textarea' | 'select' | 'multiselect' | 'switch' | 'number' | 'radio' | 'code' | 'date';
  required?: boolean;
  secret?: boolean;
  placeholder?: string;
  help?: string;
  default?: unknown;
  options?: (string | [string | number, string])[];
  options_from?: string;
  group?: string;
  show_if?: Record<string, unknown>;
};

export type DatasourceType = {
  id: number;
  code_name: string;
  name: string;
  image_source: string;
  datasource_type_category: string;
  auth_kind: 'oauth' | 'key' | 'db';
  oauth_provider: string | null;
  can_test_connection: boolean;
  has_default_settings: boolean;
  ignore_destination_table_name_config: boolean;
  source_form?: FormField[] | null;
  destination_form?: FormField[] | null;
  source_config_schema?: SourceConfigSchema | null;
};

export type SourceConfigSchema = {
  kind: 'api' | 'rdbms' | 'bigquery';
  data_to_extract?: [string, string][];
  extra_fields?: FormField[];
  time_ranges: [number, string][];
  account_picker?: boolean;
  page_picker?: boolean;
  time_range_mode?: string;
};

export type Datasource = {
  id: number;
  name: string;
  description: string;
  is_destination: boolean;
  is_active: boolean;
  is_authorized: boolean;
  datasource_type_id: number;
  datasource_type_code_name: string;
  datasource_type_name: string;
  datasource_image_source: string;
  datasource_host: string | null;
  datasource_port: string | null;
  project: string | null;
  active_connection_count: number;
  failed_connection_count: number;
  changed_on: string;
  created_on: string;
  datasource_type?: DatasourceType;
  config?: Record<string, unknown>;
  default_config?: Record<string, unknown> | null;
  token_expires_at?: string | null;
};

export type DsBrief = { id: number; name: string; image: string; source_type_code_name: string };

export type Pipeline = {
  id: number;
  name: string;
  description: string;
  status: string;
  is_active: boolean;
  dag_id: string;
  tags: string[];
  source_datasource: DsBrief;
  destination_datasource: DsBrief;
  source_name: string;
  destination_name: string;
  schedule_time: string;
  custom_schedule: string;
  extra_config: { custom_schedule: string; max_retry_attempts: number | null };
  owner: string | null;
  owner_id: number | null;
  last_run: string | null;
  next_run: string | null;
  schedule_enabled: boolean;
  created_at: string;
  // detail only
  source_datasource_id?: number;
  destination_datasource_id?: number;
  source_type_code_name?: string;
  destination_type_code_name?: string;
  load_strategy?: string;
  key_fields?: string | null;
  table_name?: string | null;
  pipeline_config_mode?: string;
  source_config?: Record<string, unknown>;
  destination_config?: Record<string, unknown>;
  run_log_latest_info?: { run_info_available: boolean; error_message: string | null; failed_tasks: { task_id: string; error_message: string }[] };
};

export type RunLog = {
  id: number;
  dag_run_id: string;
  run_type: string;
  status: string;
  start_time: string;
  end_time: string | null;
  duration: number | null;
  extra_data: { error_message?: string };
};
