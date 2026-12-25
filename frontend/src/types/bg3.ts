export interface ProjectStats {
  total_strings: number;
  vi100_translated: number;
  vi50_translated: number;
  reviewed: number;
  ai_pending_count?: number;
  human_reviewed_count?: number;
  fs_string_count: number;
  dialogs: number;
  dialog_nodes: number;
  characters: number;
  glossary_terms: number;
  maps: number;
  encounters: number;
  flags: number;
  approval_reactions: number;
  difficulty_classes: number;
  by_act: { act: string; total: number; translated_vi100: number }[];
  game_data_dir: string;
  release_dir: string;
  viethoa_synced_at?: string;
  extracted_at: string;
}

export interface ExtractState {
  running: boolean;
  phase: string;
  percent: number;
  detail: string;
  error: string;
  counts: Record<string, number>;
  started_at: string;
  finished_at: string;
}

export interface ViethoaDirCandidate {
  path: string;
  label: string;
  is_bundled: boolean;
  writable: boolean;
  readonly_reason: string;
  has_bg3vh: boolean;
  has_glossary: boolean;
  has_version_dll: boolean;
  has_voice: boolean;
}

export interface ViethoaDirInfo {
  path: string;
  resolved_root: string;
  exists: boolean;
  is_bundled: boolean;
  writable: boolean;
  readonly_reason: string;
  has_bg3vh: boolean;
  bg3vh_path: string;
  bg3vh_size: number;
  has_glossary: boolean;
  glossary_path: string;
  has_version_dll: boolean;
  has_voice: boolean;
}

export interface ViethoaSyncResult {
  direction: 'pull' | 'push';
  release_dir?: string;
  target_root?: string;
  bg3vh_path?: string;
  saved_bg3vh_path?: string;
  saved_glossary_path?: string;
  crc32?: string;
  crc32_payload?: string;
  entry_count?: number;
  gender_entry_count?: number;
  file_size?: number;
  updated_vi100?: number;
  updated_vi50?: number;
  updated_gender?: number;
  updated_total?: number;
  glossary_count?: number;
  copied_shell_files?: number;
  layout?: string;
  synced_at: string;
}

export interface ProjectStatus {
  detected: {
    game_data_dir: string;
    release_dir: string;
    bundled_viethoa_dir?: string;
    viethoa_candidates?: ViethoaDirCandidate[];
    divine_exe: string;
  };
  active_viethoa?: ViethoaDirInfo;
  stats: ProjectStats;
  extract: ExtractState;
}

export interface QaIssue {
  code: string;
  message: string;
}

export interface QaResult {
  ok: boolean;
  errors: QaIssue[];
  warnings: QaIssue[];
  ratio: number;
  en_len: number;
  vi_len: number;
}

export interface RecognizedTerm {
  start: number;
  end: number;
  matched_text: string;
  term_id: string;
  term_en: string;
  translation_vi: string;
  translation_vi50: string;
  friendly_vi: string;
  hostile_vi: string;
  indifferent_vi: string;
  category: string;
  pronoun_rule: string;
  description: string;
  priority: string;
  deprecated_found_in_vi: string | null;
}

export interface StringItem {
  handle: string;
  version: number;
  string_type: 'TranslatedString' | 'TranslatedFSString' | string;
  fs_args: { key?: string; type: string; value?: string; handle?: string; version?: number }[];
  source_en: string;
  target_vi100: string;
  target_vi50: string;
  gender_variants: { vi100?: Record<string, string>; vi50?: Record<string, string> };
  status: string;
  category_bucket?: string;
  primary_dialog_uuid?: string | null;
  primary_node_uuid?: string | null;
  primary_speaker_uuid?: string | null;
  speaker_name?: string;
  act?: string;
  map_key?: string;
  area_name?: string;
  has_approval?: number;
  has_roll?: number;
  translator_note: string;
  updated_by?: string;
  updated_at?: string;
  ai_suggest_vi100?: string;
  ai_suggest_vi50?: string;
  ai_suggest_model?: string;
  ai_suggest_at?: string;
  review_state?: 'none' | 'ai_pending' | 'human_reviewed' | string;
  qa_vi100?: QaResult;
  qa_vi50?: QaResult;
  qa_ai_vi100?: QaResult | null;
  qa_ai_vi50?: QaResult | null;
  recognized_terms?: RecognizedTerm[];
}

export interface DialogSpeaker {
  slot: number;
  uuid: string;
  name_en: string;
  name_vi: string;
  race: string;
  gender: string;
  portrait_url: string;
  portrait_key: string;
}

export interface ApprovalDelta {
  origin_uuid?: string;
  companion: string;
  delta: number;
}

export interface DialogSummary {
  dialog_uuid: string;
  name: string;
  act: string;
  map_key: string;
  area_name_vi: string;
  category: string;
  automated: number;
  synopsis: string;
  how_to_trigger: string;
  synopsis_vi?: string;
  how_to_trigger_vi?: string;
  context_ai_model?: string;
  context_ai_at?: string;
  speakers: DialogSpeaker[];
  node_count: number;
  line_count: number;
  translated_count: number;
  has_approval: number;
  approval_summary: ApprovalDelta[];
  has_roll: number;
  progress_pct: number;
}

export interface DialogFlag {
  uuid: string;
  type: string;
  value: boolean;
  name: string;
  description: string;
}

export interface DialogConsequence {
  kind: 'combat' | 'quest' | 'item' | 'party' | 'trade' | string;
  label: string;
}

export interface TaggedTextEntry {
  handle: string;
  version: number;
  type: string;
  rule_tags: string[];
  line_id: string;
  fs_args: { key?: string; type: string; value?: string; handle?: string; version?: number }[];
}

export interface DialogNode {
  dialog_uuid: string;
  node_uuid: string;
  ord_index: number;
  constructor: string;
  speaker_slot: number;
  speaker_uuid: string;
  listener_uuid: string;
  is_root: number;
  is_end: number;
  show_once: number;
  logical_name: string;
  emotion: string;
  attitude: string;
  visual_state: string;
  node_context: string;
  node_context_vi?: string;
  editor_pos: string;
  jump_target_uuid: string | null;
  jump_target_point: number | null;
  source_node_uuid: string | null;
  pop_level: number | null;
  roll_type: string | null;
  roll_ability: string | null;
  roll_skill: string | null;
  roll_dc_uuid: string | null;
  roll_dc_value: number | null;
  roll_advantage: number;
  roll_success: number | null;
  approval_rating_uuid: string | null;
  approval_deltas: ApprovalDelta[];
  check_flags: DialogFlag[];
  set_flags: DialogFlag[];
  consequences: DialogConsequence[];
  tagged_texts: TaggedTextEntry[];
  children: string[];
  parents: string[];
}

export interface DialogTreeResponse {
  dialog: DialogSummary & { root_nodes: string[]; internal_path: string };
  nodes: Record<string, DialogNode>;
  edges: { from: string; to: string; ord: number }[];
  strings: Record<string, StringItem>;
}

export interface GlossaryTerm {
  id: string;
  term_en: string;
  aliases_en: string[];
  translation_vi: string;
  translation_vi50: string;
  friendly_vi: string;
  hostile_vi: string;
  indifferent_vi: string;
  category: string;
  pronoun_rule: string;
  description: string;
  deprecated_vi: string[];
  priority: string;
  ui_fixed: number;
  updated_at: string;
}

export interface BatchPreviewItem {
  handle: string;
  speaker_name: string;
  act: string;
  map_key: string;
  source_en: string;
  before: string;
  after: string;
  tag_ok: boolean;
  errors: QaIssue[];
}

export interface ImportBatch {
  batch_id: string;
  filename: string;
  file_format: string;
  edition: string;
  total_rows: number;
  new_count: number;
  modified_count: number;
  identical_count: number;
  warning_count: number;
  created_at: string;
}

export interface ImportDiffItem {
  handle: string;
  old_vi: string;
  new_vi: string;
  diff_status: 'new' | 'modified';
  tag_ok: number;
  tag_issues: QaIssue[];
  merged: number;
  source_en: string;
  speaker_name: string;
  act: string;
  version: number;
  string_type: string;
  word_diff: { op: 'equal' | 'delete' | 'insert'; text: string }[];
}

export interface MapSubregion {
  id: string;
  name_vi: string;
  x: number;
  z: number;
  r: number;
  color: string;
}

export interface TerrainNavGrid {
  nx: number;
  nz: number;
  heights: number[];
  nav: number[];
  terrain_kind: number[];
}

export interface MapStartCoord {
  x: number;
  z: number;
  label_vi: string;
}

export interface MapStartPoint extends MapStartCoord {
  origin_starts?: Record<string, MapStartCoord>;
  entry_from?: Record<string, MapStartCoord>;
}

export interface MapRegion {
  map_key: string;
  act: string;
  display_name_vi: string;
  display_name_en: string;
  image_url: string;
  world_min_x: number;
  world_max_x: number;
  world_min_z: number;
  world_max_z: number;
  img_width: number;
  img_height: number;
  start_point?: MapStartPoint | null;
  routes: [number, number][][];
  subregions: MapSubregion[];
  encounter_count?: number;
  book_count?: number;
  elevation_samples?: [number, number, number][];
  elev_min?: number;
  elev_max?: number;
  terrain_grid?: TerrainNavGrid;
}

export type CombatPhaseKind = 'no_combat' | 'pre_combat' | 'combat_start' | 'post_combat';

export interface EncounterApproach {
  id: string;
  combat_phase?: CombatPhaseKind;
  kind: 'combat' | 'parley' | 'stealth' | 'ambush' | 'trap' | 'secret' | string;
  label: string;
  check_label: string;
  skill: string | null;
  ability: string | null;
  dc: number | null;
  win: string;
  lose: string;
  dialog_uuid: string;
  entry_node_uuid: string;
}

export interface MapEncounter {
  encounter_id: string;
  map_key: string;
  title_vi: string;
  title_en: string;
  encounter_type: 'npc' | 'monster' | 'ambush' | 'trap' | 'secret_event' | 'waypoint' | string;
  world_x: number;
  world_y?: number;
  world_z: number;
  radius: number;
  summary_vi: string;
  summary_en?: string;
  portrait_url: string;
  speaker_uuid: string;
  speaker_race_vi?: string;
  speaker_gender?: string;
  primary_dialog_uuid: string;
  dialog_name?: string;
  line_count?: number;
  translated_count?: number;
  progress_pct: number;
  is_curated: number;
  approaches: EncounterApproach[];
}

export interface MapBook {
  book_id: string;
  map_key: string;
  book_kind: 'book' | 'letter' | 'journal' | 'scroll' | 'tablet' | string;
  world_x: number;
  world_y: number;
  world_z: number;
  title_handle: string;
  title_version: number;
  title_string_type: string;
  title_en: string;
  title_vi100: string;
  title_vi50: string;
  content_handle: string;
  content_version: number;
  content_string_type: string;
  content_en: string;
  content_vi100: string;
  content_vi50: string;
  status: string;
  review_state: string;
}

export interface CampEveningReaction {
  encounter_id: string;
  title_vi: string;
  dialog_name: string;
  dialog_uuid: string;
  summary_vi: string;
  line_count: number;
  progress_pct: number;
}

export interface CampSleepEvent {
  id: string;
  title_vi: string;
  kind_label: string;
  dialog_name: string;
  dialog_uuid: string;
  speaker_hint: string;
  summary_vi: string;
  is_primary: boolean;
  origin_hint?: string;
  line_count: number;
  progress_pct: number;
}

export interface CampStoryNight {
  night_id: string;
  order: number;
  act_label: string;
  title_vi: string;
  subtitle_vi: string;
  evening_reactions: CampEveningReaction[];
  sleep_events: CampSleepEvent[];
}

export interface CampCatalogDialog {
  dialog_uuid: string;
  name: string;
  phase_tag: string;
  line_count: number;
  progress_pct: number;
  summary_vi: string;
}

export interface CampStorylineResponse {
  nights: CampStoryNight[];
  total_camp_dialogs: number;
  catalog: CampCatalogDialog[];
}

export interface VoiceStatusResponse {
  available: boolean;
  total_handles: number;
  voice_pak_path: string;
  decoder_ready: boolean;
}

export interface PartyBanterLine {
  node_uuid: string;
  handle: string;
  speaker_uuid: string;
  speaker_name_vi: string;
  portrait_url: string;
  text_vi100: string;
  text_vi50: string;
  text_en: string;
  has_voice: boolean;
  voice_url: string;
}

export type CompanionAttitudeTier = 'hostile' | 'cold' | 'neutral' | 'friendly' | 'trusted' | 'romance';

export interface PartyBanterPayload {
  dialog_uuid: string;
  name: string;
  summary_vi: string;
  attitude_tag?: 'romance' | 'tension' | 'friendly' | 'neutral' | string;
  attitude_label_vi?: string;
  total_matching_pool: number;
  remaining_unheard: number;
  lines: PartyBanterLine[];
}

export interface DiceResult {
  dc: number;
  bonus: number;
  mode: string;
  success_pct: number;
  fail_pct: number;
  needed_roll: number;
  rolls: number[];
  natural: number;
  total: number;
  success: boolean;
  label: string;
}

export type ActiveTab = 'dashboard' | 'dialogs' | 'map2d' | 'strings' | 'glossary' | 'diff' | 'ai';

export interface AiPreset {
  id: 'vilao' | 'openai' | 'deepseek' | 'custom' | string;
  label: string;
  base_url: string;
  default_model: string;
  env_key: string;
  description: string;
}

export interface AiProfile {
  id: string;
  name: string;
  preset: 'vilao' | 'openai' | 'deepseek' | 'custom' | string;
  base_url: string;
  model: string;
  temperature: number;
  max_tokens: number;
  timeout_sec: number;
  concurrency_default: number;
  has_api_key: boolean;
  api_key_masked: string;
  key_source: 'local_config' | 'env' | 'none' | string;
}

export interface AiTokenUsage {
  prompt_tokens: number;
  completion_tokens: number;
  total_tokens: number;
}

export interface AiTokenStats {
  session: AiTokenUsage & {
    session_started_at: string;
    request_count: number;
    by_model: (AiTokenUsage & { model: string; requests: number })[];
  };
  cumulative: AiTokenUsage & {
    request_count: number;
  };
}

export interface AiSettingsResponse {
  active_profile_id: string;
  system_prompt: string;
  default_system_prompt: string;
  profiles: AiProfile[];
  presets: AiPreset[];
  storage_file: string;
  tokens: AiTokenStats;
}

export interface AiContextPreview {
  speaker: { name: string; name_en: string; gender: string; race: string };
  listener: { name: string; name_en: string; gender: string; race: string };
  dialog_name: string;
  emotion: string;
  synopsis: string;
  prev_count: number;
  next_count: number;
  glossary_count: number;
  required_tags: string[];
  required_placeholders: string[];
}

export interface AiSuggestResult {
  handle: string;
  edition: 'vi100' | 'vi50';
  suggested_text: string;
  qa: QaResult;
  matched_terms: { term_en: string; translation_vi: string; pronoun_rule: string }[];
  context_preview: AiContextPreview;
  model: string;
  latency_ms: number;
  usage: AiTokenUsage;
  string_item?: StringItem;
}

export interface AiSuggestBranchResult {
  total: number;
  succeeded: number;
  items: {
    handle: string;
    ok: boolean;
    suggested_text: string;
    qa: QaResult | null;
    usage: AiTokenUsage;
    error: string;
  }[];
  usage_sum: AiTokenUsage;
  updated_strings: Record<string, StringItem>;
}

export interface AiBatchJob {
  job_id: string;
  status: 'idle' | 'running' | 'paused' | 'completed' | 'cancelled' | 'error' | string;
  edition: 'vi100' | 'vi50';
  profile_id: string;
  profile_name: string;
  model: string;
  concurrency: number;
  apply_to_empty: boolean;
  filters: Record<string, unknown>;
  total_items: number;
  completed_items: number;
  succeeded_items: number;
  tag_warning_items: number;
  failed_items: number;
  prompt_tokens: number;
  completion_tokens: number;
  total_tokens: number;
  last_error: string;
  created_at: string;
  updated_at: string;
  percent: number;
  is_active: boolean;
}

export interface AiBatchItem {
  job_id: string;
  ord: number;
  handle: string;
  item_status: 'pending' | 'done' | 'warning' | 'error' | 'skipped' | string;
  suggested_text: string;
  applied_to_empty: number;
  tag_ok: number;
  tag_issues: QaIssue[];
  prompt_tokens: number;
  completion_tokens: number;
  error_msg: string;
  updated_at: string;
  source_en: string;
  target_vi100: string;
  target_vi50: string;
  speaker_name: string;
  act: string;
  review_state: string;
  primary_dialog_uuid?: string | null;
  primary_node_uuid?: string | null;
}

export interface AiContextStats {
  dialogs_synopsis_total: number;
  dialogs_synopsis_vi: number;
  dialogs_trigger_total: number;
  dialogs_trigger_vi: number;
  nodes_context_total: number;
  nodes_context_vi: number;
}

export interface AiTranslateContextResult {
  dialog_uuid: string;
  synopsis_vi: string;
  how_to_trigger_vi: string;
  node_contexts_vi: Record<string, string>;
  context_ai_model: string;
  context_ai_at: string;
  model: string;
  latency_ms: number;
  usage: AiTokenUsage;
  translated_nodes_count: number;
  cached: boolean;
}

export interface AiTranslateContextBatchResult {
  total_targeted: number;
  succeeded: number;
  failed: number;
  errors: { dialog_uuid: string; name: string; error: string }[];
  usage_sum: AiTokenUsage;
  stats: AiContextStats;
}
