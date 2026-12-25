import type {
  CompanionAttitudeTier,
  DialogNode,
  MapEncounter,
  MapRegion,
  MapStartCoord,
  StringItem,
  TaggedTextEntry,
} from '../types/bg3';

export type { CompanionAttitudeTier };

export type PlayerGenderCode = 'M' | 'F' | 'X';

export type PlayerPresetId =
  | 'tav'
  | 'dark_urge'
  | 'gale'
  | 'shadowheart'
  | 'astarion'
  | 'laezel'
  | 'wyll'
  | 'karlach';

export type CompanionId =
  | 'shadowheart'
  | 'astarion'
  | 'gale'
  | 'laezel'
  | 'wyll'
  | 'karlach'
  | 'halsin'
  | 'minthara'
  | 'jaheira'
  | 'minsc';

export interface CompanionRosterItem {
  id: CompanionId;
  nameVi: string;
  shortVi: string;
  subtitleVi: string;
  uuid: string;
  extraUuids?: string[];
  worldEncounterIds: string[];
  portraitUrl: string;
  speakerTags: string[];
  flagTokens: string[];
  datingFlags: string[];
  partneredFlags: string[];
}

export interface AttitudeTierMeta {
  id: CompanionAttitudeTier;
  score: number;
  emoji: string;
  shortVi: string;
  labelVi: string;
  descVi: string;
  pillClass: string;
}

export const ATTITUDE_TIERS: AttitudeTierMeta[] = [
  {
    id: 'hostile',
    score: -45,
    emoji: '💢',
    shortVi: 'Thù địch',
    labelVi: '💢 Thù địch (-45)',
    descVi: 'Thiện cảm rất thấp (< -20): Mở lời chào gay gắt & ưu tiên tán chuyện căng thẳng / nghi kỵ',
    pillClass: 'border-rose-400/65 bg-rose-950/85 text-rose-200',
  },
  {
    id: 'cold',
    score: -10,
    emoji: '❄️',
    shortVi: 'Lạnh nhạt',
    labelVi: '❄️ Lạnh nhạt (-10)',
    descVi: 'Thiện cảm âm (-20 .. -1): Dè chừng, chưa hóa giải mâu thuẫn nội bộ (PreFight)',
    pillClass: 'border-orange-400/60 bg-orange-950/80 text-orange-200',
  },
  {
    id: 'neutral',
    score: 10,
    emoji: '⚖️',
    shortVi: 'Trung lập',
    labelVi: '⚖️ Trung lập (+10)',
    descVi: 'Thiện cảm mặc định (0 .. +19): Hội thoại & tán chuyện khám phá tiêu chuẩn',
    pillClass: 'border-[#55486E] bg-[#211A30] text-[#E6DAC3]',
  },
  {
    id: 'friendly',
    score: 45,
    emoji: '🤝',
    shortVi: 'Thân thiện',
    labelVi: '🤝 Thân thiện (+45)',
    descVi: 'Thiện cảm tốt (+20 .. +59): Đã hòa giải bất hòa (Peace), mở nhánh thoại cởi mở',
    pillClass: 'border-emerald-400/60 bg-emerald-950/80 text-emerald-200',
  },
  {
    id: 'trusted',
    score: 80,
    emoji: '🌟',
    shortVi: 'Tri kỷ',
    labelVi: '🌟 Tri kỷ (+80)',
    descVi: 'Thiện cảm cực cao (≥ +60): Mở các nhánh tâm sự sâu kín & tín nhiệm tuyệt đối',
    pillClass: 'border-sky-400/65 bg-sky-950/85 text-sky-200',
  },
  {
    id: 'romance',
    score: 90,
    emoji: '💕',
    shortVi: 'Hẹn hò',
    labelVi: '💕 Hẹn hò (+90)',
    descVi: 'Đang hẹn hò / gắn bó lãng mạn: Mở nhánh thoại tình cảm & tán chuyện trêu ghẹo (_ROM_)',
    pillClass: 'border-pink-400/70 bg-pink-950/85 text-pink-200',
  },
];

export function getAttitudeTierMeta(tier?: CompanionAttitudeTier | null): AttitudeTierMeta {
  return ATTITUDE_TIERS.find((t) => t.id === tier) || ATTITUDE_TIERS[2];
}

export interface PlayerPreset {
  id: PlayerPresetId;
  nameVi: string;
  shortVi: string;
  subtitleVi: string;
  isOriginCompanion: boolean;
  lockedGender: PlayerGenderCode | null;
  defaultGender: PlayerGenderCode;
  uuid: string;
  extraUuids?: string[];
  encounterMatchIds?: string[];
  originTags: string[];
  avatarFlag?: string;
  portraitUrl: string;
  pawnColorHex: number;
}

export interface PlayerIdentity {
  presetId: PlayerPresetId;
  gender: PlayerGenderCode;
}

export const GENDER_OPTIONS: { code: PlayerGenderCode; symbol: string; labelVi: string; shortVi: string }[] = [
  { code: 'M', symbol: '♂', labelVi: 'Nam (Male)', shortVi: 'Nam' },
  { code: 'F', symbol: '♀', labelVi: 'Nữ (Female)', shortVi: 'Nữ' },
  { code: 'X', symbol: '⚧', labelVi: 'Phi nhị giới / Trung tính (Non-binary)', shortVi: 'Trung tính' },
];

export const PLAYER_PRESETS: PlayerPreset[] = [
  {
    id: 'tav',
    nameVi: 'Tav (Nhân vật tự tạo)',
    shortVi: 'Tav',
    subtitleVi: 'Tự chọn giới tính • Gặp đủ cả 6 Đồng đội gốc',
    isOriginCompanion: false,
    lockedGender: null,
    defaultGender: 'M',
    uuid: 'player',
    originTags: ['REALLY_GENERIC'],
    portraitUrl: '',
    pawnColorHex: 0x10b981,
  },
  {
    id: 'dark_urge',
    nameVi: 'Dục Vọng Hắc Ám (Dark Urge)',
    shortVi: 'Dark Urge',
    subtitleVi: 'Tự chọn giới tính • Mở nhánh thoại sát tính đặc trưng',
    isOriginCompanion: false,
    lockedGender: null,
    defaultGender: 'M',
    uuid: 'c66bc36f-7cb0-41fa-92f0-6d81d7d17ba3',
    originTags: ['REALLY_DARK_URGE', 'DARK_URGE'],
    portraitUrl:
      '/api/assets/portrait/7eecb199-6397-e553-7d36-d55c5ca363c9-EQP_CC_Sorcerer_StormSorcery_(Icon_Dragonborn_Male)',
    pawnColorHex: 0xdc2626,
  },
  {
    id: 'gale',
    nameVi: 'Gale',
    shortVi: 'Gale',
    subtitleVi: 'Nhân loại • Pháp sư (Nam cố định)',
    isOriginCompanion: true,
    lockedGender: 'M',
    defaultGender: 'M',
    uuid: 'ad9af97d-75da-406a-ae13-7071c563f604',
    extraUuids: ['3ac52eb2-25de-4338-a28e-48e3006729ed'],
    encounterMatchIds: ['enc_wld_gale', 'enc_camp_gale'],
    originTags: ['REALLY_GALE'],
    avatarFlag: 'GLO_Origin_Avatar_Gale',
    portraitUrl: '/api/assets/portrait/9f2b34c6-7914-efec-0f17-24a8a3abc758-EQ_Gale_(Icon_Origin_Gale)',
    pawnColorHex: 0x7c3aed,
  },
  {
    id: 'shadowheart',
    nameVi: 'Shadowheart',
    shortVi: 'Shadowheart',
    subtitleVi: 'Bán Elf • Giáo sĩ Shar (Nữ cố định)',
    isOriginCompanion: true,
    lockedGender: 'F',
    defaultGender: 'F',
    uuid: '3ed74f06-3c60-42dc-83f6-f034cb47c679',
    encounterMatchIds: ['enc_tut_shadowheart', 'enc_wld_shadowheart', 'enc_camp_shadowheart'],
    originTags: ['REALLY_SHADOWHEART'],
    avatarFlag: 'GLO_Origin_Avatar_Shadowheart',
    portraitUrl: '/api/assets/portrait/9ab62da4-a028-c237-b5b9-ca897f62b771-EQ_Shadowheart_(Icon_Origin_Shadowheart)',
    pawnColorHex: 0x9333ea,
  },
  {
    id: 'astarion',
    nameVi: 'Astarion',
    shortVi: 'Astarion',
    subtitleVi: 'Ma Cà Rồng High Elf • Đạo tặc (Nam cố định)',
    isOriginCompanion: true,
    lockedGender: 'M',
    defaultGender: 'M',
    uuid: 'c7c13742-bacd-460a-8f65-f864fe41f255',
    encounterMatchIds: ['enc_wld_astarion', 'enc_camp_astarion'],
    originTags: ['REALLY_ASTARION'],
    avatarFlag: 'GLO_Origin_Avatar_Astarion',
    portraitUrl: '/api/assets/portrait/4c344a90-588a-59a9-5495-3fc33893b3b0-EQ_Astarion_(Icon_Origin_Astarion)',
    pawnColorHex: 0xe11d48,
  },
  {
    id: 'laezel',
    nameVi: "Lae'zel",
    shortVi: "Lae'zel",
    subtitleVi: 'Githyanki • Chiến binh (Nữ cố định)',
    isOriginCompanion: true,
    lockedGender: 'F',
    defaultGender: 'F',
    uuid: '58a69333-40bf-8358-1d17-fff240d7fb12',
    extraUuids: ['7539b969-dccb-45d7-1f34-bee8202dc799'],
    encounterMatchIds: ['enc_tut_laezel', 'enc_wld_laezel', 'enc_camp_laezel'],
    originTags: ['REALLY_LAEZEL', 'GITHYANKI', 'REALLY_GITHYANKI'],
    avatarFlag: 'GLO_Origin_Avatar_Laezel',
    portraitUrl: '/api/assets/portrait/1088f4ee-579b-b49e-72cc-7ecc5fc5be79-EQ_Laezel_(Icon_Origin_Laezel)',
    pawnColorHex: 0xca8a04,
  },
  {
    id: 'wyll',
    nameVi: 'Wyll',
    shortVi: 'Wyll',
    subtitleVi: 'Nhân loại • Thuật sĩ Khế ước (Nam cố định)',
    isOriginCompanion: true,
    lockedGender: 'M',
    defaultGender: 'M',
    uuid: 'c774d764-4a17-48dc-b470-32ace9ce447d',
    encounterMatchIds: ['enc_wld_wyll', 'enc_camp_wyll'],
    originTags: ['REALLY_WYLL', 'WYLL'],
    avatarFlag: 'GLO_Origin_Avatar_Wyll',
    portraitUrl: '/api/assets/portrait/bdeebe6f-4e34-ae70-5f25-ea0eadb77a34-EQ_Wyll_(Icon_Origin_Wyll)',
    pawnColorHex: 0x2563eb,
  },
  {
    id: 'karlach',
    nameVi: 'Karlach',
    shortVi: 'Karlach',
    subtitleVi: 'Tiefling • Cuồng chiến (Nữ cố định)',
    isOriginCompanion: true,
    lockedGender: 'F',
    defaultGender: 'F',
    uuid: '2c76687d-93a2-477b-8b18-8a14b549304c',
    encounterMatchIds: ['enc_wld_karlach', 'enc_camp_karlach'],
    originTags: ['REALLY_KARLACH', 'TIEFLING', 'REALLY_TIEFLING'],
    avatarFlag: 'GLO_Origin_Avatar_Karlach',
    portraitUrl: '/api/assets/portrait/ce24301b-f705-ab7d-4354-d51ab93c5ae3-EQ_Karlach_(Icon_Origin_Karlach)',
    pawnColorHex: 0xea580c,
  },
];

export const COMPANION_ROSTER: CompanionRosterItem[] = [
  {
    id: 'shadowheart',
    nameVi: 'Shadowheart',
    shortVi: 'Shadowheart',
    subtitleVi: 'Giáo sĩ Shar • Bán Elf',
    uuid: '3ed74f06-3c60-42dc-83f6-f034cb47c679',
    worldEncounterIds: ['enc_tut_shadowheart', 'enc_wld_shadowheart'],
    portraitUrl: '/api/assets/portrait/9ab62da4-a028-c237-b5b9-ca897f62b771-EQ_Shadowheart_(Icon_Origin_Shadowheart)',
    speakerTags: ['REALLY_SHADOWHEART', 'HALFELF', 'REALLY_HALFELF', 'CLERIC'],
    flagTokens: ['shadowheartinclusion', 'shadowheart_inparty'],
    datingFlags: ['ori_state_datingshadowheart'],
    partneredFlags: ['ori_state_partneredwithshadowheart'],
  },
  {
    id: 'astarion',
    nameVi: 'Astarion',
    shortVi: 'Astarion',
    subtitleVi: 'Đạo tặc Ma Cà Rồng • High Elf',
    uuid: 'c7c13742-bacd-460a-8f65-f864fe41f255',
    worldEncounterIds: ['enc_wld_astarion'],
    portraitUrl: '/api/assets/portrait/4c344a90-588a-59a9-5495-3fc33893b3b0-EQ_Astarion_(Icon_Origin_Astarion)',
    speakerTags: ['REALLY_ASTARION', 'ELF', 'REALLY_ELF', 'ROGUE'],
    flagTokens: ['astarioninclusion', 'astarion_inparty'],
    datingFlags: ['ori_state_datingastarion'],
    partneredFlags: ['ori_state_partneredwithastarion'],
  },
  {
    id: 'gale',
    nameVi: 'Gale',
    shortVi: 'Gale',
    subtitleVi: 'Pháp sư Waterdeep • Nhân loại',
    uuid: 'ad9af97d-75da-406a-ae13-7071c563f604',
    extraUuids: ['3ac52eb2-25de-4338-a28e-48e3006729ed'],
    worldEncounterIds: ['enc_wld_gale'],
    portraitUrl: '/api/assets/portrait/9f2b34c6-7914-efec-0f17-24a8a3abc758-EQ_Gale_(Icon_Origin_Gale)',
    speakerTags: ['REALLY_GALE', 'HUMAN', 'REALLY_HUMAN', 'WIZARD'],
    flagTokens: ['galeinclusion', 'gale_inparty'],
    datingFlags: ['ori_state_datinggale'],
    partneredFlags: ['ori_state_partneredwithgale'],
  },
  {
    id: 'laezel',
    nameVi: "Lae'zel",
    shortVi: "Lae'zel",
    subtitleVi: 'Chiến binh Githyanki',
    uuid: '58a69333-40bf-8358-1d17-fff240d7fb12',
    extraUuids: ['7539b969-dccb-45d7-1f34-bee8202dc799'],
    worldEncounterIds: ['enc_tut_laezel', 'enc_wld_laezel'],
    portraitUrl: '/api/assets/portrait/1088f4ee-579b-b49e-72cc-7ecc5fc5be79-EQ_Laezel_(Icon_Origin_Laezel)',
    speakerTags: ['REALLY_LAEZEL', 'GITHYANKI', 'REALLY_GITHYANKI', 'FIGHTER'],
    flagTokens: ['laezelinclusion', 'laezel_inparty'],
    datingFlags: ['ori_state_datinglaezel'],
    partneredFlags: ['ori_state_partneredwithlaezel'],
  },
  {
    id: 'wyll',
    nameVi: 'Wyll',
    shortVi: 'Wyll',
    subtitleVi: 'Kiếm sĩ Biên Cương • Thuật sĩ',
    uuid: 'c774d764-4a17-48dc-b470-32ace9ce447d',
    worldEncounterIds: ['enc_wld_wyll'],
    portraitUrl: '/api/assets/portrait/bdeebe6f-4e34-ae70-5f25-ea0eadb77a34-EQ_Wyll_(Icon_Origin_Wyll)',
    speakerTags: ['REALLY_WYLL', 'WYLL', 'HUMAN', 'REALLY_HUMAN', 'WARLOCK'],
    flagTokens: ['wyllinclusion', 'wyllspokeinclusion', 'wyll_inparty'],
    datingFlags: ['ori_state_datingwithwyll', 'ori_state_datingwyll'],
    partneredFlags: ['ori_state_partneredwithwyll'],
  },
  {
    id: 'karlach',
    nameVi: 'Karlach',
    shortVi: 'Karlach',
    subtitleVi: 'Cuồng chiến Tiefling',
    uuid: '2c76687d-93a2-477b-8b18-8a14b549304c',
    worldEncounterIds: ['enc_wld_karlach'],
    portraitUrl: '/api/assets/portrait/ce24301b-f705-ab7d-4354-d51ab93c5ae3-EQ_Karlach_(Icon_Origin_Karlach)',
    speakerTags: ['REALLY_KARLACH', 'TIEFLING', 'REALLY_TIEFLING', 'BARBARIAN'],
    flagTokens: ['karlachinclusion', 'karlach_inparty'],
    datingFlags: ['ori_state_datingkarlach'],
    partneredFlags: ['ori_state_partneredwithkarlach'],
  },
  {
    id: 'halsin',
    nameVi: 'Halsin',
    shortVi: 'Halsin',
    subtitleVi: 'Đại Druid Rừng Sồi • Wood Elf',
    uuid: '7628bc0e-52b8-42a7-856a-13a6fd413323',
    worldEncounterIds: [],
    portraitUrl: '/api/assets/portrait/b7830265-b4d4-3419-bd41-1fe1099ccf16-EQ_Halsin_(Icon_Halsin)',
    speakerTags: ['REALLY_HALSIN', 'ELF', 'REALLY_ELF', 'DRUID'],
    flagTokens: ['halsininclusion', 'halsin_inparty', 'glo_halsin_inparty'],
    datingFlags: ['ori_state_datinghalsin'],
    partneredFlags: ['ori_state_partneredwithhalsin', 'ori_state_partneredwithhalsinsecondary'],
  },
  {
    id: 'minthara',
    nameVi: 'Minthara',
    shortVi: 'Minthara',
    subtitleVi: 'Hiệp sĩ Thệ ước • Drow',
    uuid: '25721313-0c15-4935-8176-9f134385451b',
    worldEncounterIds: ['enc_wld_goblin_camp'],
    portraitUrl: '/api/assets/portrait/383236f9-c7ab-7163-4638-d2e2702ec513-GOB_DrowCommander_(Icon_Minthara)',
    speakerTags: ['REALLY_MINTHARA', 'DROWELF', 'REALLY_LOLTHDROWELF', 'PALADIN'],
    flagTokens: ['mintharainclusion', 'drowcommander_event_inclusion', 'minthara_inparty'],
    datingFlags: ['ori_state_datingminthara'],
    partneredFlags: ['ori_state_partneredwithminthara'],
  },
  {
    id: 'jaheira',
    nameVi: 'Jaheira',
    shortVi: 'Jaheira',
    subtitleVi: 'Thủ lĩnh Hội Harper • Bán Elf',
    uuid: '91b6b200-7d00-4d62-8dc9-99e8339dfa1a',
    worldEncounterIds: ['enc_scl_lastlight'],
    portraitUrl: '/api/assets/portrait/966e8a68-24a0-fd94-8323-74f7b091df7c-EQP_Jaheira_(Icon_Jaheira)',
    speakerTags: ['REALLY_JAHEIRA', 'HALFELF', 'REALLY_HALFELF', 'DRUID'],
    flagTokens: ['jaheirainclusion', 'jaheira_inparty', 'glo_jaheira_inparty'],
    datingFlags: [],
    partneredFlags: [],
  },
  {
    id: 'minsc',
    nameVi: 'Minsc (& Boo)',
    shortVi: 'Minsc',
    subtitleVi: 'Cung thủ xứ Rashemen • Nhân loại',
    uuid: '0de603c5-42e2-4811-9dad-f652de080eba',
    worldEncounterIds: ['enc_cty_minsc'],
    portraitUrl: '/api/assets/portrait/b933b9ae-e37a-95ff-0801-1dd31069ecfc-EQP_Minsc_(Icon_Minsc)',
    speakerTags: ['REALLY_MINSC', 'HUMAN', 'REALLY_HUMAN', 'RANGER'],
    flagTokens: ['minscinclusion', 'minsc_inparty', 'glo_minsc_inparty'],
    datingFlags: [],
    partneredFlags: [],
  },
];

const PLAYER_PROFILE_STORAGE_KEY = 'bg3_vh_player_identity_v1';
const PARTY_ROSTER_STORAGE_KEY = 'bg3_vh_party_companions_v1';
const COMPANION_ATTITUDES_STORAGE_KEY = 'bg3_vh_companion_attitudes_v1';
export const DEFAULT_PARTY_COMPANIONS: CompanionId[] = ['shadowheart', 'astarion', 'gale'];
export const STANDARD_COMPANION_PRIORITY: CompanionId[] = [
  'shadowheart',
  'astarion',
  'gale',
  'laezel',
  'wyll',
  'karlach',
  'halsin',
  'jaheira',
  'minsc',
  'minthara',
];

/**
 * Standard BG3 4-person party = 1 Player Character + 3 Companions.
 * Excludes the player's own Origin ID (e.g. playing Astarion picks Shadowheart + Gale + Lae'zel = 3 companions + 1 player = 4).
 */
export function getStandardPartyCompanions(presetId: PlayerPresetId): CompanionId[] {
  return STANDARD_COMPANION_PRIORITY.filter((cid) => cid !== presetId).slice(0, 3);
}

const VALID_ATTITUDE_SET = new Set<string>(ATTITUDE_TIERS.map((t) => t.id));

export function buildDefaultCompanionAttitudes(
  defaultTier: CompanionAttitudeTier = 'neutral',
): Record<CompanionId, CompanionAttitudeTier> {
  const out = {} as Record<CompanionId, CompanionAttitudeTier>;
  for (const c of COMPANION_ROSTER) {
    out[c.id] = defaultTier;
  }
  return out;
}

export function loadCompanionAttitudes(): Record<CompanionId, CompanionAttitudeTier> {
  const base = buildDefaultCompanionAttitudes('neutral');
  try {
    const raw = localStorage.getItem(COMPANION_ATTITUDES_STORAGE_KEY);
    if (!raw) return base;
    const parsed = JSON.parse(raw);
    if (!parsed || typeof parsed !== 'object') return base;
    for (const c of COMPANION_ROSTER) {
      const val = parsed[c.id];
      if (typeof val === 'string' && VALID_ATTITUDE_SET.has(val)) {
        base[c.id] = val as CompanionAttitudeTier;
      }
    }
    return base;
  } catch {
    return base;
  }
}

export function saveCompanionAttitudes(attitudes: Record<CompanionId, CompanionAttitudeTier>): void {
  try {
    localStorage.setItem(COMPANION_ATTITUDES_STORAGE_KEY, JSON.stringify(attitudes));
  } catch {
    // ignore storage quota errors
  }
}

/**
 * Build a UUID -> CompanionAttitudeTier map for the backend POST /api/maps/party/banter endpoint.
 */
export function buildPartyAttitudesByUuid(
  attitudes: Partial<Record<CompanionId, CompanionAttitudeTier>>,
): Record<string, CompanionAttitudeTier> {
  const out: Record<string, CompanionAttitudeTier> = {};
  for (const c of COMPANION_ROSTER) {
    const tier = attitudes[c.id] || 'neutral';
    out[c.uuid.toLowerCase()] = tier;
    for (const ex of c.extraUuids || []) {
      out[ex.toLowerCase()] = tier;
    }
  }
  return out;
}

export function sanitizePartyCompanions(ids: readonly string[], presetId: PlayerPresetId): CompanionId[] {
  const validIds = new Set<string>(COMPANION_ROSTER.map((c) => c.id));
  const out: CompanionId[] = [];
  for (const raw of ids) {
    if (validIds.has(raw) && raw !== presetId && !out.includes(raw as CompanionId)) {
      out.push(raw as CompanionId);
    }
  }
  return out;
}

export function loadPartyCompanions(presetId: PlayerPresetId): CompanionId[] {
  try {
    const raw = localStorage.getItem(PARTY_ROSTER_STORAGE_KEY);
    if (!raw) return getStandardPartyCompanions(presetId);
    const parsed = JSON.parse(raw);
    if (!Array.isArray(parsed)) return getStandardPartyCompanions(presetId);
    return sanitizePartyCompanions(parsed.map(String), presetId);
  } catch {
    return getStandardPartyCompanions(presetId);
  }
}

export function savePartyCompanions(ids: CompanionId[]): void {
  try {
    localStorage.setItem(PARTY_ROSTER_STORAGE_KEY, JSON.stringify(ids));
  } catch {
    // ignore storage quota errors
  }
}

export function findCompanionByUuid(uuid?: string | null): CompanionRosterItem | null {
  const u = (uuid || '').trim().toLowerCase();
  if (!u || u === 'player' || u === 'narrator') return null;
  for (const c of COMPANION_ROSTER) {
    if (c.uuid.toLowerCase() === u) return c;
    if (c.extraUuids?.some((ex) => ex.toLowerCase() === u)) return c;
  }
  return null;
}

/**
 * Assemble all active speaker UUIDs in the walking squad (Player Origin UUID if playing an Origin + selected Party Companions)
 * so PB_* Party Banters include both companion-to-companion AND player-Origin-to-companion banters!
 */
export function getActivePartyUuids(preset: PlayerPreset, partyIds: readonly CompanionId[]): string[] {
  const uuids: string[] = [];
  if (preset.isOriginCompanion && preset.uuid && preset.uuid !== 'player') {
    uuids.push(preset.uuid);
  }
  for (const cid of partyIds) {
    const comp = COMPANION_ROSTER.find((c) => c.id === cid);
    if (comp && comp.id !== preset.id && !uuids.includes(comp.uuid)) {
      uuids.push(comp.uuid);
    }
  }
  return uuids;
}

export function getPlayerPreset(id: PlayerPresetId): PlayerPreset {
  return PLAYER_PRESETS.find((p) => p.id === id) || PLAYER_PRESETS[0];
}

export function loadPlayerIdentity(): PlayerIdentity {
  try {
    const raw = localStorage.getItem(PLAYER_PROFILE_STORAGE_KEY);
    if (!raw) return { presetId: 'tav', gender: 'M' };
    const parsed = JSON.parse(raw);
    const preset = getPlayerPreset(parsed?.presetId);
    const g: PlayerGenderCode =
      preset.lockedGender ||
      (parsed?.gender === 'F' || parsed?.gender === 'X' || parsed?.gender === 'M' ? parsed.gender : 'M');
    return { presetId: preset.id, gender: g };
  } catch {
    return { presetId: 'tav', gender: 'M' };
  }
}

export function savePlayerIdentity(identity: PlayerIdentity): void {
  try {
    localStorage.setItem(PLAYER_PROFILE_STORAGE_KEY, JSON.stringify(identity));
  } catch {
    // ignore quota errors
  }
}

export function getGenderSymbol(g: PlayerGenderCode): string {
  return g === 'F' ? '♀' : g === 'X' ? '⚧' : '♂';
}

const KNOWN_FEMALE_SPEAKERS = new Set([
  "lae'zel",
  'laezel',
  'shadowheart',
  'karlach',
  'minthara',
  'jaheira',
  'alfira',
  'kagha',
  'nettie',
  'ethel',
  'auntie ethel',
  'dì ethel',
  'orin',
  'isobel',
  'mizora',
  'narrator',
  'người dẫn truyện',
]);

const KNOWN_MALE_SPEAKERS = new Set([
  'gale',
  'astarion',
  'wyll',
  'halsin',
  'minsc',
  'withers',
  'gortash',
  'raphael',
  'nere',
  'zevlor',
  'dammon',
  'volo',
]);

export function normalizeNpcGender(raw?: string | null, speakerName?: string | null): PlayerGenderCode {
  const s = (raw || '').trim().toLowerCase();
  if (s === 'male' || s === 'm' || s === 'nam') return 'M';
  if (s === 'female' || s === 'f' || s === 'nữ' || s === 'nu') return 'F';
  const nm = (speakerName || '').trim().toLowerCase();
  if (nm) {
    if (KNOWN_FEMALE_SPEAKERS.has(nm)) return 'F';
    if (KNOWN_MALE_SPEAKERS.has(nm)) return 'M';
  }
  return 'X';
}

/**
 * World Exclusion Rule 1 (Self-Origin):
 * If the player IS an Origin character (e.g. Gale), they can NEVER encounter another NPC copy of themselves on any map (including Camp).
 */
export function isEncounterExcludedForPlayer(enc: MapEncounter, preset: PlayerPreset): boolean {
  if (!preset.isOriginCompanion) return false;
  const spk = (enc.speaker_uuid || '').toLowerCase();
  if (spk && spk === preset.uuid.toLowerCase()) return true;
  if (spk && preset.extraUuids?.some((u) => u.toLowerCase() === spk)) return true;
  if (preset.encounterMatchIds?.includes(enc.encounter_id)) return true;
  return false;
}

export interface EncounterExclusionResult {
  excluded: boolean;
  reason: 'self_origin' | 'in_party' | null;
  companionId?: CompanionId;
  companionNameVi?: string;
}

/**
 * World Exclusion Rule 1 + Rule 2 (Already-Recruited Active Party Companions):
 *  - Rule 1: On ALL maps (including Camp), the player's own Origin Avatar cannot appear as a separate NPC clone.
 *  - Rule 2: On non-Camp World Maps (mapKey !== 'CAMP_Main_A'), any companion currently checked into the player's
 *    Active Party (`partyCompanionIds`) is already travelling with the player — so their standalone world recruitment /
 *    captive / ambush encounter pins (e.g. Lae'zel trapped in the Tiefling cage, Gale stuck in the sigil portal,
 *    Shadowheart unconscious on the beach) are hidden from the 3D/2D world map!
 *    Inside Camp (`CAMP_Main_A`), active party companions DO stand at their tents so the player can talk to them.
 */
export function getEncounterExclusionReason(
  enc: MapEncounter,
  preset: PlayerPreset,
  partyCompanionIds: readonly CompanionId[],
  mapKey: string,
): EncounterExclusionResult {
  if (isEncounterExcludedForPlayer(enc, preset)) {
    return {
      excluded: true,
      reason: 'self_origin',
      companionNameVi: preset.shortVi,
    };
  }

  if (mapKey && mapKey !== 'CAMP_Main_A' && partyCompanionIds.length > 0) {
    const spk = (enc.speaker_uuid || '').trim().toLowerCase();
    for (const cid of partyCompanionIds) {
      const comp = COMPANION_ROSTER.find((c) => c.id === cid);
      if (!comp) continue;
      const matchesEncId = comp.worldEncounterIds.includes(enc.encounter_id);
      const matchesUuid = Boolean(
        spk &&
          (spk === comp.uuid.toLowerCase() || comp.extraUuids?.some((ex) => ex.toLowerCase() === spk)),
      );
      if (matchesEncId || matchesUuid) {
        return {
          excluded: true,
          reason: 'in_party',
          companionId: comp.id,
          companionNameVi: comp.shortVi,
        };
      }
    }
  }

  return { excluded: false, reason: null };
}

/**
 * Resolve the official in-game Larian Act / Level starting coordinate for the active Player Character
 * and transition direction.
 */
export function resolveActStartPoint(
  map: MapRegion,
  preset: PlayerPreset,
  fromMapKey?: string | null,
): MapStartCoord | null {
  const sp = map.start_point;
  if (!sp || typeof sp.x !== 'number' || typeof sp.z !== 'number') {
    return null;
  }
  if (fromMapKey && fromMapKey !== 'CAMP_Main_A' && sp.entry_from?.[fromMapKey]) {
    return sp.entry_from[fromMapKey];
  }
  if (sp.origin_starts?.[preset.id]) {
    return sp.origin_starts[preset.id];
  }
  return { x: sp.x, z: sp.z, label_vi: sp.label_vi };
}

const KNOWN_ORIGIN_IDENTITY_FLAGS = new Set([
  'REALLY_GENERIC',
  'REALLY_DARK_URGE',
  'DARK_URGE',
  'REALLY_GALE',
  'REALLY_SHADOWHEART',
  'REALLY_ASTARION',
  'REALLY_LAEZEL',
  'REALLY_WYLL',
  'WYLL',
  'REALLY_KARLACH',
  'REALLY_HALSIN',
  'REALLY_MINTHARA',
  'REALLY_JAHEIRA',
  'REALLY_MINSC',
  'GLO_ORIGIN_AVATAR_GALE',
  'GLO_ORIGIN_AVATAR_SHADOWHEART',
  'GLO_ORIGIN_AVATAR_ASTARION',
  'GLO_ORIGIN_AVATAR_LAEZEL',
  'GLO_ORIGIN_AVATAR_WYLL',
  'GLO_ORIGIN_AVATAR_KARLACH',
]);

const DEAD_DEV_FLAGS = new Set(['IMPOSSIBLE', 'DEBUG', 'COVERAGE', 'DEPRECATED']);

function evalCompanionInclusionFlag(
  rawFlagName: string,
  activePartySet: ReadonlySet<CompanionId>,
  preset: PlayerPreset,
): boolean | null {
  const low = rawFlagName.trim().toLowerCase();
  if (!low) return null;
  for (const comp of COMPANION_ROSTER) {
    if (comp.flagTokens.some((tok) => low.includes(tok))) {
      return activePartySet.has(comp.id);
    }
  }
  if (low === 'avatar') return true;
  if (low === 'gen_maxplayercountreached') return activePartySet.size >= 3;
  if (low === 'ori_inclusion_pickedatrandom' || low === 'ori_inclusion_pickedatrandom2') {
    return activePartySet.size > 0;
  }
  void preset;
  return null;
}

function evalAttitudeOrRomanceFlag(
  rawFlagName: string,
  attitudes: Partial<Record<CompanionId, CompanionAttitudeTier>> | undefined,
  targetCompanion: CompanionRosterItem | null,
  activePartySet: ReadonlySet<CompanionId>,
): boolean | null {
  const low = rawFlagName.trim().toLowerCase();
  if (!low) return null;

  const appMatch = low.match(/^approval_atleast_(-?\d+)_for_sp\d+$/);
  if (appMatch) {
    const threshold = Number(appMatch[1]);
    const tier = (targetCompanion ? attitudes?.[targetCompanion.id] : undefined) || 'neutral';
    const score = getAttitudeTierMeta(tier).score;
    return score >= threshold;
  }

  for (const comp of COMPANION_ROSTER) {
    if (comp.datingFlags.includes(low) || comp.partneredFlags.includes(low)) {
      return (attitudes?.[comp.id] || 'neutral') === 'romance';
    }
  }

  const romancedIds = COMPANION_ROSTER.filter((c) => (attitudes?.[c.id] || 'neutral') === 'romance').map((c) => c.id);

  if (low === 'ori_state_partnered' || low === 'ori_state_dating') {
    return romancedIds.length > 0;
  }
  if (low === 'ori_state_partneredcompanionincluded') {
    return romancedIds.some((cid) => activePartySet.has(cid));
  }
  if (low === 'ori_state_doubledating') {
    return romancedIds.length >= 2;
  }
  if (low === 'ori_state_stablerelationship') {
    return romancedIds.length <= 1;
  }
  if (low === 'ori_state_recruited') {
    return targetCompanion ? activePartySet.has(targetCompanion.id) : true;
  }
  if (
    low.startsWith('ori_state_waspartneredwith') ||
    low.startsWith('ori_state_wasdating') ||
    low.startsWith('ori_state_chosepartnerover') ||
    low.startsWith('ori_state_handledbreakupwith') ||
    low === 'ori_state_widowed'
  ) {
    return false;
  }

  return null;
}

function evalIdentityTagOrFlag(
  upperName: string,
  preset: PlayerPreset,
  gender: PlayerGenderCode,
  isPlayerSpeaker: boolean,
): boolean | null {
  if (KNOWN_ORIGIN_IDENTITY_FLAGS.has(upperName)) {
    if (preset.originTags.some((t) => t.toUpperCase() === upperName)) return true;
    if (preset.avatarFlag && preset.avatarFlag.toUpperCase() === upperName) return true;
    return false;
  }
  if (isPlayerSpeaker) {
    if (upperName === 'MALE') return gender === 'M';
    if (upperName === 'FEMALE') return gender === 'F';
  }
  return null;
}

export interface DialogPartyContext {
  partyIds?: readonly CompanionId[];
  primaryNpcUuid?: string;
  allowAllCampCompanions?: boolean;
  attitudes?: Partial<Record<CompanionId, CompanionAttitudeTier>>;
}

export function getPartyInterjectionCompanion(
  node: DialogNode,
  partyCtx?: DialogPartyContext,
): CompanionRosterItem | null {
  const comp = findCompanionByUuid(node.speaker_uuid);
  if (!comp) return null;
  const primary = (partyCtx?.primaryNpcUuid || '').trim().toLowerCase();
  if (
    primary &&
    (comp.uuid.toLowerCase() === primary || comp.extraUuids?.some((ex) => ex.toLowerCase() === primary))
  ) {
    return null;
  }
  if (partyCtx?.allowAllCampCompanions) return null;
  if (partyCtx?.partyIds && !partyCtx.partyIds.includes(comp.id)) return null;
  return comp;
}

/**
 * Detect whether a companion greeting root_node is a pure Attitude / Romance greeting
 * (rather than an unverified one-off mid-game quest reaction root), so changing a companion's
 * Attitude tier immediately selects their matching hostile / neutral / friendly / trusted / romance greeting!
 */
export function scoreCompanionRootGreeting(node: DialogNode): number {
  const flags = node.check_flags || [];
  if (flags.length === 0) return 1; // clean default fallback greeting (e.g. "How can I help?")
  let hasAttitudeOrRomance = false;
  for (const fl of flags) {
    const raw = (fl.name || '').trim();
    const low = raw.toLowerCase();
    const upper = raw.toUpperCase();
    if (low.startsWith('approval_atleast_') || low.startsWith('ori_state_')) {
      hasAttitudeOrRomance = true;
      continue;
    }
    if (low === 'avatar' || KNOWN_ORIGIN_IDENTITY_FLAGS.has(upper) || upper === 'MALE' || upper === 'FEMALE') {
      continue;
    }
    // Contains unverified quest/story-event state flag -> lower priority than pure attitude/standard greetings
    return 0;
  }
  return hasAttitudeOrRomance ? 2 : 1;
}

/**
 * Filter dialogue nodes that contradict the active Player Character, Gender, Active Party Roster, or Companion Attitude:
 *  1. Reject dead developer/debug nodes (IMPOSSIBLE, DEBUG, COVERAGE, DEPRECATED).
 *  2. If playing an Origin companion (e.g. Gale), a third-party NPC companion node spoken by Gale cannot fire.
 *  3. If a non-primary node is spoken by one of the 10 Companions (interjection!), allow it ONLY when that companion
 *     is currently in the player's party.
 *  4. Evaluate companion inclusion flags, numeric `Approval_AtLeast_<N>_For_Sp*` thresholds, and `ORI_State_Dating*` /
 *     `ORI_State_PartneredWith*` romance flags against each companion's configured Attitude tier!
 */
export function isDialogNodeAllowedForPlayer(
  node: DialogNode,
  preset: PlayerPreset,
  gender: PlayerGenderCode,
  partyCtx?: DialogPartyContext,
): boolean {
  const isPlayerSpk =
    node.constructor === 'TagQuestion' ||
    node.speaker_uuid === 'player' ||
    ((node.constructor === 'ActiveRoll' || node.constructor === 'PassiveRoll') &&
      (node.speaker_uuid === 'player' || node.speaker_slot === 1));

  // Prevent clone companion interjection when player IS that Origin companion
  if (
    preset.isOriginCompanion &&
    !isPlayerSpk &&
    node.speaker_uuid &&
    (node.speaker_uuid.toLowerCase() === preset.uuid.toLowerCase() ||
      preset.extraUuids?.some((u) => u.toLowerCase() === node.speaker_uuid.toLowerCase()))
  ) {
    return false;
  }

  const activePartySet = new Set<CompanionId>(partyCtx?.partyIds ?? DEFAULT_PARTY_COMPANIONS);
  const spkCompanion = !isPlayerSpk ? findCompanionByUuid(node.speaker_uuid) : null;
  const primaryCompanion = findCompanionByUuid(partyCtx?.primaryNpcUuid);
  const targetCompanion = spkCompanion || primaryCompanion;
  const primary = (partyCtx?.primaryNpcUuid || '').trim().toLowerCase();
  const isPrimaryEncounterSpeaker = Boolean(
    spkCompanion &&
      primary &&
      (spkCompanion.uuid.toLowerCase() === primary ||
        spkCompanion.extraUuids?.some((ex) => ex.toLowerCase() === primary)),
  );

  // Third-party companion interjection gate: companion MUST be in the player's active party!
  if (spkCompanion && !isPrimaryEncounterSpeaker && !partyCtx?.allowAllCampCompanions) {
    if (!activePartySet.has(spkCompanion.id)) {
      return false;
    }
  }

  for (const fl of node.check_flags || []) {
    const rawName = (fl.name || '').trim();
    const upper = rawName.toUpperCase();

    if (DEAD_DEV_FLAGS.has(upper)) {
      if (Boolean(fl.value) === true) return false;
      continue;
    }

    const attVal = evalAttitudeOrRomanceFlag(rawName, partyCtx?.attitudes, targetCompanion, activePartySet);
    if (attVal !== null) {
      if (attVal !== Boolean(fl.value)) return false;
      continue;
    }

    const partyFlagVal = evalCompanionInclusionFlag(rawName, activePartySet, preset);
    if (partyFlagVal !== null) {
      if (partyFlagVal !== Boolean(fl.value)) return false;
      continue;
    }

    // When a node is spoken BY a Companion (e.g. Shadowheart's ORI_Inclusion interjection carrying REALLY_SHADOWHEART),
    // REALLY_<COMP> checks the speaking companion's identity rather than the Player Avatar!
    if (spkCompanion && KNOWN_ORIGIN_IDENTITY_FLAGS.has(upper)) {
      const matchesSpkComp = spkCompanion.speakerTags.some((t) => t.toUpperCase() === upper);
      if (matchesSpkComp !== Boolean(fl.value)) return false;
      continue;
    }

    const actual = evalIdentityTagOrFlag(upper, preset, gender, isPlayerSpk);
    if (actual !== null && actual !== Boolean(fl.value)) {
      return false;
    }
  }
  return true;
}

/**
 * Select the best TaggedTextEntry on a node for the active Player Origin & Gender.
 */
export function pickTaggedTextForPlayer(
  entries: TaggedTextEntry[] | undefined,
  preset: PlayerPreset,
  gender: PlayerGenderCode,
  isPlayerSpeaker: boolean,
): TaggedTextEntry | undefined {
  if (!entries || entries.length === 0) return undefined;
  if (entries.length === 1) return entries[0];

  let bestMatch: TaggedTextEntry | undefined;
  let bestScore = -1;

  for (const entry of entries) {
    const tags = entry.rule_tags || [];
    let conflicted = false;
    let score = 0;

    for (const rawTag of tags) {
      const upper = rawTag.trim().toUpperCase();
      const res = evalIdentityTagOrFlag(upper, preset, gender, isPlayerSpeaker);
      if (res === false) {
        conflicted = true;
        break;
      }
      if (res === true) {
        score += 10;
      }
    }

    if (conflicted) continue;
    const effectiveScore = score > 0 ? score : tags.length === 0 ? 2 : 1;
    if (effectiveScore > bestScore) {
      bestScore = effectiveScore;
      bestMatch = entry;
    }
  }

  return bestMatch || entries[0];
}

/**
 * BG3 8-Slot Gender Variant Resolver:
 *   Default (slot -1): M→M
 *   Slot 0: M→F, Slot 1: M→X, Slot 2: F→M, Slot 3: F→F, Slot 4: F→X, Slot 5: X→M, Slot 6: X→F, Slot 7: X→X
 */
export function getGenderVariantSlot(
  speakerG: PlayerGenderCode,
  listenerG: PlayerGenderCode,
): { slot: number; code: string } {
  const code = `${speakerG}→${listenerG}`;
  switch (code) {
    case 'M→F':
      return { slot: 0, code };
    case 'M→X':
      return { slot: 1, code };
    case 'F→M':
      return { slot: 2, code };
    case 'F→F':
      return { slot: 3, code };
    case 'F→X':
      return { slot: 4, code };
    case 'X→M':
      return { slot: 5, code };
    case 'X→F':
      return { slot: 6, code };
    case 'X→X':
      return { slot: 7, code };
    default:
      return { slot: -1, code: 'M→M' };
  }
}

export function resolveLocalizedLineForGender(
  st: StringItem | undefined | null,
  edition: 'vi100' | 'vi50',
  speakerG: PlayerGenderCode,
  listenerG: PlayerGenderCode,
  draftOverrideBase?: string,
  draftOverrideSlots?: Record<string, string>,
): { textVi: string; usedSlot: number; pairCode: string } {
  const { slot, code } = getGenderVariantSlot(speakerG, listenerG);
  if (!st) return { textVi: draftOverrideBase || '', usedSlot: -1, pairCode: code };

  const slotsMap = draftOverrideSlots ?? st.gender_variants?.[edition] ?? {};
  if (slot >= 0) {
    const variant = slotsMap[String(slot)];
    if (typeof variant === 'string' && variant.trim() !== '') {
      return { textVi: variant, usedSlot: slot, pairCode: code };
    }
  }

  const baseVi =
    draftOverrideBase !== undefined
      ? draftOverrideBase
      : edition === 'vi50'
        ? st.target_vi50 || st.target_vi100 || ''
        : st.target_vi100 || '';
  return { textVi: baseVi || st.source_en, usedSlot: -1, pairCode: code };
}
