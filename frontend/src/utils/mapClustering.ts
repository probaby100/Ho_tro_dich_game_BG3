import type { MapBook, MapEncounter, MapRegion } from '../types/bg3';

export type MapPinItem =
  | {
      kind: 'enc';
      key: string;
      worldX: number;
      worldZ: number;
      stageX: number;
      stageZ: number;
      enc: MapEncounter;
    }
  | {
      kind: 'book';
      key: string;
      worldX: number;
      worldZ: number;
      stageX: number;
      stageZ: number;
      book: MapBook;
    };

export interface MapPinCluster {
  clusterId: string;
  worldX: number;
  worldZ: number;
  stageX: number;
  stageZ: number;
  items: MapPinItem[];
  encItems: MapEncounter[];
  bookItems: MapBook[];
  leadEnc: MapEncounter | null;
  leadBook: MapBook | null;
}

export interface MapStageDimensions {
  spanX: number;
  spanZ: number;
  stageW: number;
  stageD: number;
  worldToStage: (wx: number, wz: number) => [number, number];
}

export function computeMapStageDimensions(map: MapRegion): MapStageDimensions {
  const spanX = Math.max(1, map.world_max_x - map.world_min_x);
  const spanZ = Math.max(1, map.world_max_z - map.world_min_z);
  const aspect = spanX / spanZ;
  const stageW = aspect >= 1 ? 116 : Math.max(68, 116 * aspect);
  const stageD = aspect >= 1 ? Math.max(64, 116 / aspect) : 116;

  const worldToStage = (wx: number, wz: number): [number, number] => {
    const u = (wx - map.world_min_x) / spanX;
    const v = 1 - (wz - map.world_min_z) / spanZ;
    return [
      Math.max(-stageW * 0.498, Math.min(stageW * 0.498, (u - 0.5) * stageW)),
      Math.max(-stageD * 0.498, Math.min(stageD * 0.498, (v - 0.5) * stageD)),
    ];
  };

  return { spanX, spanZ, stageW, stageD, worldToStage };
}

export function buildMapPinClusters(params: {
  map: MapRegion;
  encounters: MapEncounter[];
  books: MapBook[];
  showBooks: boolean;
  radiusStage: number;
  zWeight?: number;
}): MapPinCluster[] {
  const { map, encounters, books, showBooks, radiusStage, zWeight = 1.0 } = params;
  const { worldToStage } = computeMapStageDimensions(map);

  // Deterministic priority order: curated NPCs -> auto NPCs -> collectible books
  const allItems: MapPinItem[] = [];
  const curatedEncs = encounters.filter((e) => e.is_curated === 1);
  const autoEncs = encounters.filter((e) => e.is_curated !== 1);

  for (const enc of curatedEncs) {
    const [stageX, stageZ] = worldToStage(enc.world_x, enc.world_z);
    allItems.push({
      kind: 'enc',
      key: `enc:${enc.encounter_id}`,
      worldX: enc.world_x,
      worldZ: enc.world_z,
      stageX,
      stageZ,
      enc,
    });
  }

  for (const enc of autoEncs) {
    const [stageX, stageZ] = worldToStage(enc.world_x, enc.world_z);
    allItems.push({
      kind: 'enc',
      key: `enc:${enc.encounter_id}`,
      worldX: enc.world_x,
      worldZ: enc.world_z,
      stageX,
      stageZ,
      enc,
    });
  }

  if (showBooks) {
    for (const book of books) {
      const [stageX, stageZ] = worldToStage(book.world_x, book.world_z);
      allItems.push({
        kind: 'book',
        key: `book:${book.book_id}`,
        worldX: book.world_x,
        worldZ: book.world_z,
        stageX,
        stageZ,
        book,
      });
    }
  }

  const makeCluster = (group: MapPinItem[]): MapPinCluster => {
    const encItems: MapEncounter[] = [];
    const bookItems: MapBook[] = [];
    for (const it of group) {
      if (it.kind === 'enc') encItems.push(it.enc);
      else bookItems.push(it.book);
    }
    const leadEnc = encItems[0] || null;
    const leadBook = bookItems[0] || null;

    let worldX: number;
    let worldZ: number;
    let stageX: number;
    let stageZ: number;

    if (leadEnc) {
      const leadItem = group.find((it) => it.kind === 'enc' && it.enc.encounter_id === leadEnc.encounter_id) || group[0];
      worldX = leadItem.worldX;
      worldZ = leadItem.worldZ;
      stageX = leadItem.stageX;
      stageZ = leadItem.stageZ;
    } else if (group.length === 1) {
      worldX = group[0].worldX;
      worldZ = group[0].worldZ;
      stageX = group[0].stageX;
      stageZ = group[0].stageZ;
    } else {
      const n = group.length;
      worldX = group.reduce((s, it) => s + it.worldX, 0) / n;
      worldZ = group.reduce((s, it) => s + it.worldZ, 0) / n;
      stageX = group.reduce((s, it) => s + it.stageX, 0) / n;
      stageZ = group.reduce((s, it) => s + it.stageZ, 0) / n;
    }

    const clusterId = group.length === 1 ? group[0].key : `cluster:${group[0].key}`;
    return {
      clusterId,
      worldX,
      worldZ,
      stageX,
      stageZ,
      items: group,
      encItems,
      bookItems,
      leadEnc,
      leadBook,
    };
  };

  if (radiusStage <= 0) {
    return allItems.map((it) => makeCluster([it]));
  }

  const assigned = new Uint8Array(allItems.length);
  const clusters: MapPinCluster[] = [];

  for (let i = 0; i < allItems.length; i++) {
    if (assigned[i]) continue;
    assigned[i] = 1;
    const seed = allItems[i];
    const group: MapPinItem[] = [seed];

    // Pass 1: absorb unassigned items within radiusStage of seed
    for (let j = i + 1; j < allItems.length; j++) {
      if (assigned[j]) continue;
      const cand = allItems[j];
      const dSeed = Math.hypot(cand.stageX - seed.stageX, (cand.stageZ - seed.stageZ) * zWeight);
      if (dSeed <= radiusStage) {
        assigned[j] = 1;
        group.push(cand);
      }
    }

    // Pass 2: absorb tight immediate neighbors of group centroid without infinite chaining
    if (group.length >= 2) {
      const cx = group.reduce((s, it) => s + it.stageX, 0) / group.length;
      const cz = group.reduce((s, it) => s + it.stageZ, 0) / group.length;
      const centroidRadius = radiusStage * 0.88;
      const maxSeedRadius = radiusStage * 1.35;
      for (let j = i + 1; j < allItems.length; j++) {
        if (assigned[j]) continue;
        const cand = allItems[j];
        const dCent = Math.hypot(cand.stageX - cx, (cand.stageZ - cz) * zWeight);
        if (dCent <= centroidRadius) {
          const dSeed = Math.hypot(cand.stageX - seed.stageX, (cand.stageZ - seed.stageZ) * zWeight);
          if (dSeed <= maxSeedRadius) {
            assigned[j] = 1;
            group.push(cand);
          }
        }
      }
    }

    clusters.push(makeCluster(group));
  }

  return clusters;
}
