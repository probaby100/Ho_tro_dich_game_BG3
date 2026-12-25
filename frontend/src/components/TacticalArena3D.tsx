import React, { useEffect, useMemo, useRef, useState } from 'react';
import * as THREE from 'three';
import { BookOpen, Check, Compass, MessageSquare, User } from 'lucide-react';
import { getGenderSymbol, type PlayerGenderCode, type PlayerPreset } from '../data/playerOrigins';
import type { MapBook, MapEncounter, MapRegion, MapStartCoord, TerrainNavGrid } from '../types/bg3';
import { buildMapPinClusters, type MapPinCluster } from '../utils/mapClustering';
import { MapPinClusterPopover } from './MapPinClusterPopover';

export interface WalkRequest {
  id: number;
  destWx: number;
  destWz: number;
  purpose: 'move' | 'npc' | 'book';
  label: string;
  enc?: MapEncounter;
  book?: MapBook;
  instant?: boolean;
}

interface Props {
  map: MapRegion;
  playerPreset: PlayerPreset;
  playerGender: PlayerGenderCode;
  encounters: MapEncounter[];
  books: MapBook[];
  showBooks: boolean;
  collectedBookIds: Set<string>;
  exclamationIds?: Set<string>;
  campNightMode?: boolean;
  startCoord?: MapStartCoord | null;
  selectedEnc: MapEncounter | null;
  selectedBook: MapBook | null;
  walkRequest: WalkRequest | null;
  skipWalkTick: number;
  walkSpeedMult: 1 | 2;
  inDialog: boolean;
  inBookReader: boolean;
  cameraPresetTick: { kind: 'reset' | 'top' | 'rotateL' | 'rotateR'; n: number };
  onGroundClick: (wx: number, wz: number) => void;
  onSelectEncounter: (enc: MapEncounter, doubleClicked: boolean) => void;
  onTalkEncounter: (enc: MapEncounter) => void;
  onSelectBook: (book: MapBook, doubleClicked: boolean) => void;
  onWalkProgress: (walking: boolean, remainingMeters: number) => void;
  onWalkArrived: (req: WalkRequest, finalWx: number, finalWz: number) => void;
}

const MESH_NX = 164;
const MESH_NZ = 124;
const MAX_PATH_DOTS = 140;

const TYPE_RING_COLOR: Record<string, string> = {
  npc: '#38BDF8',
  monster: '#F87171',
  ambush: '#FBBF24',
  trap: '#FB923C',
  secret_event: '#C084FC',
  waypoint: '#2DD4BF',
};

interface MapBiomePalette {
  sky: number;
  fog: number;
  rockDark: string;
  rockMid: string;
  rockPeak: string;
  waterHex: number;
  waterEmissive: number;
  waterOpacity: number;
}

function getPalette(mapKey: string): MapBiomePalette {
  switch (mapKey) {
    case 'TUT_Avernus_C':
      return {
        sky: 0x1b090d,
        fog: 0x260c12,
        rockDark: '#2c1118',
        rockMid: '#4e1d26',
        rockPeak: '#7f332c',
        waterHex: 0xc23018,
        waterEmissive: 0x5c1106,
        waterOpacity: 0.78,
      };
    case 'UND_Underdark':
      return {
        sky: 0x090b18,
        fog: 0x0f1328,
        rockDark: '#161b30',
        rockMid: '#2a3052',
        rockPeak: '#564782',
        waterHex: 0x123d5e,
        waterEmissive: 0x071a2e,
        waterOpacity: 0.72,
      };
    case 'CRE_Main_A':
      return {
        sky: 0x16202e,
        fog: 0x1f2d40,
        rockDark: '#2f353b',
        rockMid: '#5d615e',
        rockPeak: '#cbd5e1', // Snow-dusted mountain peaks!
        waterHex: 0x1e5c78,
        waterEmissive: 0x081e2b,
        waterOpacity: 0.65,
      };
    case 'SCL_Main_A':
      return {
        sky: 0x0b1017,
        fog: 0x111923,
        rockDark: '#171f26',
        rockMid: '#2d3742',
        rockPeak: '#515b6b',
        waterHex: 0x103b3e,
        waterEmissive: 0x05191c,
        waterOpacity: 0.74,
      };
    case 'CTY_Main_A':
      return {
        sky: 0x151b26,
        fog: 0x1d2534,
        rockDark: '#2c333d',
        rockMid: '#56524d',
        rockPeak: '#857d71',
        waterHex: 0x154c68,
        waterEmissive: 0x071d2b,
        waterOpacity: 0.76,
      };
    case 'CAMP_Main_A':
      return {
        sky: 0x141926,
        fog: 0x1c2133,
        rockDark: '#2b302c',
        rockMid: '#58574c',
        rockPeak: '#8f8776',
        waterHex: 0x124e63,
        waterEmissive: 0x061f2b,
        waterOpacity: 0.76,
      };
    default: // WLD_Main_A
      return {
        sky: 0x131c26,
        fog: 0x1b2735,
        rockDark: '#2a332d',
        rockMid: '#54554b',
        rockPeak: '#8e8676',
        waterHex: 0x135669,
        waterEmissive: 0x06212b,
        waterOpacity: 0.74,
      };
  }
}

/** 8-directional A* Ground & Road Pathfinder on the real BG3 112x84 terrain_grid. */
function findGroundPathStage(
  tg: TerrainNavGrid | undefined,
  startStage: [number, number],
  goalStage: [number, number],
  stageW: number,
  stageD: number,
  sampleHeight: (sx: number, sz: number) => number,
): THREE.Vector3[] {
  if (!tg || tg.nx < 4 || tg.nz < 4) {
    return [
      new THREE.Vector3(startStage[0], sampleHeight(startStage[0], startStage[1]), startStage[1]),
      new THREE.Vector3(goalStage[0], sampleHeight(goalStage[0], goalStage[1]), goalStage[1]),
    ];
  }

  const { nx, nz, nav, heights } = tg;
  const stageToCell = (sx: number, sz: number): [number, number] => {
    const u = Math.max(0, Math.min(1, sx / stageW + 0.5));
    const v = Math.max(0, Math.min(1, sz / stageD + 0.5));
    return [
      Math.max(0, Math.min(nx - 1, Math.round(u * (nx - 1)))),
      Math.max(0, Math.min(nz - 1, Math.round(v * (nz - 1)))),
    ];
  };
  const cellToStage = (cx: number, cz: number): [number, number] => [
    (cx / (nx - 1) - 0.5) * stageW,
    (cz / (nz - 1) - 0.5) * stageD,
  ];

  const snapWalkable = (cx0: number, cz0: number): [number, number] => {
    if (nav[cz0 * nx + cx0] > 0) return [cx0, cz0];
    let best: [number, number] = [cx0, cz0];
    let bestD = 9999;
    for (let r = 1; r <= 16; r++) {
      for (let dz = -r; dz <= r; dz++) {
        const qz = cz0 + dz;
        if (qz < 0 || qz >= nz) continue;
        for (let dx = -r; dx <= r; dx++) {
          const qx = cx0 + dx;
          if (qx < 0 || qx >= nx) continue;
          const nv = nav[qz * nx + qx];
          if (nv > 0) {
            const d = Math.hypot(dx, dz) + (nv === 1 ? -0.25 : 0);
            if (d < bestD) {
              bestD = d;
              best = [qx, qz];
            }
          }
        }
      }
      if (bestD < 999) return best;
    }
    return best;
  };

  const [sx0, sz0] = stageToCell(startStage[0], startStage[1]);
  const [gx0, gz0] = stageToCell(goalStage[0], goalStage[1]);
  const [scx, scz] = snapWalkable(sx0, sz0);
  const [gcx, gcz] = snapWalkable(gx0, gz0);

  const startIdx = scz * nx + scx;
  const goalIdx = gcz * nx + gcx;
  if (startIdx === goalIdx) {
    const [fx, fz] = nav[gz0 * nx + gx0] > 0 ? goalStage : cellToStage(gcx, gcz);
    return [new THREE.Vector3(fx, sampleHeight(fx, fz), fz)];
  }

  const total = nx * nz;
  const gScore = new Float32Array(total).fill(1e12);
  const parent = new Int32Array(total).fill(-1);
  const closed = new Uint8Array(total);

  // Min-heap [f, idx]
  const heapF: number[] = [0];
  const heapI: number[] = [startIdx];
  gScore[startIdx] = 0;

  const pushHeap = (f: number, idx: number) => {
    heapF.push(f);
    heapI.push(idx);
    let i = heapF.length - 1;
    while (i > 0) {
      const p = (i - 1) >> 1;
      if (heapF[p] <= heapF[i]) break;
      [heapF[p], heapF[i]] = [heapF[i], heapF[p]];
      [heapI[p], heapI[i]] = [heapI[i], heapI[p]];
      i = p;
    }
  };

  const popHeap = (): number => {
    const top = heapI[0];
    const lastF = heapF.pop()!;
    const lastI = heapI.pop()!;
    if (heapF.length > 0) {
      heapF[0] = lastF;
      heapI[0] = lastI;
      let i = 0;
      const n = heapF.length;
      while (true) {
        let s = i;
        const l = i * 2 + 1;
        const r = l + 1;
        if (l < n && heapF[l] < heapF[s]) s = l;
        if (r < n && heapF[r] < heapF[s]) s = r;
        if (s === i) break;
        [heapF[i], heapF[s]] = [heapF[s], heapF[i]];
        [heapI[i], heapI[s]] = [heapI[s], heapI[i]];
        i = s;
      }
    }
    return top;
  };

  const dirs = [
    [-1, 0, 1.0],
    [1, 0, 1.0],
    [0, -1, 1.0],
    [0, 1, 1.0],
    [-1, -1, 1.4142],
    [1, -1, 1.4142],
    [-1, 1, 1.4142],
    [1, 1, 1.4142],
  ] as const;

  let reached = startIdx;
  let closestH = 1e12;

  while (heapI.length > 0) {
    const u = popHeap();
    if (closed[u]) continue;
    closed[u] = 1;
    if (u === goalIdx) {
      reached = u;
      break;
    }
    const ux = u % nx;
    const uz = (u / nx) | 0;
    const hRem = Math.hypot(ux - gcx, uz - gcz);
    if (hRem < closestH) {
      closestH = hRem;
      reached = u;
    }
    const uh = heights[u];

    for (let d = 0; d < 8; d++) {
      const dx = dirs[d][0];
      const dz = dirs[d][1];
      const vx = ux + dx;
      const vz = uz + dz;
      if (vx < 0 || vx >= nx || vz < 0 || vz >= nz) continue;
      const v = vz * nx + vx;
      if (closed[v]) continue;
      const nv = nav[v];
      if (nv === 0) continue;
      // Prevent diagonal corner-cutting across blocked water/walls
      if (dx !== 0 && dz !== 0) {
        if (nav[uz * nx + vx] === 0 && nav[vz * nx + ux] === 0) continue;
      }
      const slope = Math.abs(heights[v] - uh);
      // Roads & bridges (nv===1) have lowest cost so character naturally follows real roads!
      const baseCost = nv === 1 ? 0.92 : nv === 2 ? 2.45 : 5.4;
      const stepCost = dirs[d][2] * (baseCost + slope * 1.65);
      const candG = gScore[u] + stepCost;
      if (candG < gScore[v]) {
        gScore[v] = candG;
        parent[v] = u;
        const octDx = Math.abs(vx - gcx);
        const octDz = Math.abs(vz - gcz);
        const heur = (Math.max(octDx, octDz) + 0.4142 * Math.min(octDx, octDz)) * 0.9;
        pushHeap(candG + heur, v);
      }
    }
  }

  // Reconstruct cell chain
  const cells: [number, number][] = [];
  let cur = reached;
  while (cur !== -1) {
    cells.push([cur % nx, (cur / nx) | 0]);
    if (cur === startIdx) break;
    cur = parent[cur];
  }
  cells.reverse();

  // Gentle road-preserving smoothing: average consecutive cell centers without ever crossing blocked cells
  const rawPts: [number, number][] = cells.map(([cx, cz]) => cellToStage(cx, cz));
  if (rawPts.length > 0) {
    rawPts[0] = startStage;
    if (reached === goalIdx && nav[gz0 * nx + gx0] > 0) {
      rawPts[rawPts.length - 1] = goalStage;
    }
  }

  // Chaikin corner-rounding pass (2 iterations) so grid turns become natural curved road bends
  let smooth = rawPts;
  for (let pass = 0; pass < 2 && smooth.length >= 3; pass++) {
    const next: [number, number][] = [smooth[0]];
    for (let i = 0; i < smooth.length - 1; i++) {
      const p0 = smooth[i];
      const p1 = smooth[i + 1];
      const q: [number, number] = [p0[0] * 0.75 + p1[0] * 0.25, p0[1] * 0.75 + p1[1] * 0.25];
      const r: [number, number] = [p0[0] * 0.25 + p1[0] * 0.75, p0[1] * 0.25 + p1[1] * 0.75];
      next.push(q, r);
    }
    next.push(smooth[smooth.length - 1]);
    smooth = next;
  }

  // Resample every ~0.55 stage units hugging exact 3D terrain elevation
  const out: THREE.Vector3[] = [];
  for (let i = 0; i < smooth.length; i++) {
    const [px, pz] = smooth[i];
    if (out.length === 0) {
      out.push(new THREE.Vector3(px, sampleHeight(px, pz), pz));
      continue;
    }
    const prev = out[out.length - 1];
    const segLen = Math.hypot(px - prev.x, pz - prev.z);
    if (segLen < 0.22 && i < smooth.length - 1) continue;
    const divs = Math.max(1, Math.ceil(segLen / 0.55));
    for (let s = 1; s <= divs; s++) {
      const t = s / divs;
      const ix = prev.x + (px - prev.x) * t;
      const iz = prev.z + (pz - prev.z) * t;
      out.push(new THREE.Vector3(ix, sampleHeight(ix, iz), iz));
    }
  }
  return out;
}

export const TacticalArena3D: React.FC<Props> = ({
  map,
  playerPreset,
  playerGender,
  encounters,
  books,
  showBooks,
  collectedBookIds,
  exclamationIds,
  campNightMode = false,
  startCoord,
  selectedEnc,
  selectedBook,
  walkRequest,
  skipWalkTick,
  walkSpeedMult,
  inDialog,
  inBookReader,
  cameraPresetTick,
  onGroundClick,
  onSelectEncounter,
  onTalkEncounter,
  onSelectBook,
  onWalkProgress,
  onWalkArrived,
}) => {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const overlayRef = useRef<HTMLDivElement | null>(null);
  const [camDistBucket, setCamDistBucket] = useState<number>(54);
  const [openCluster, setOpenCluster] = useState<{
    clusterId: string;
    x: number;
    y: number;
    w: number;
    h: number;
  } | null>(null);

  const syncZoomBucket = (distVal: number) => {
    const b = Math.max(12, Math.min(108, Math.round(distVal / 6) * 6));
    setCamDistBucket((prev) => (prev === b ? prev : b));
  };

  const cbRef = useRef({
    onGroundClick,
    onSelectEncounter,
    onTalkEncounter,
    onSelectBook,
    onWalkProgress,
    onWalkArrived,
  });
  cbRef.current = {
    onGroundClick,
    onSelectEncounter,
    onTalkEncounter,
    onSelectBook,
    onWalkProgress,
    onWalkArrived,
  };

  // True aspect-preserving 3D terrain model built from map.terrain_grid
  const terrainModel = useMemo(() => {
    const spanX = Math.max(1, map.world_max_x - map.world_min_x);
    const spanZ = Math.max(1, map.world_max_z - map.world_min_z);
    const aspect = spanX / spanZ;
    const stageW = aspect >= 1 ? 116 : Math.max(68, 116 * aspect);
    const stageD = aspect >= 1 ? Math.max(64, 116 / aspect) : 116;

    const tg = map.terrain_grid;
    const gNx = tg?.nx || 112;
    const gNz = tg?.nz || 84;
    const gHeights = tg?.heights || [];
    const gKind = tg?.terrain_kind || [];

    const worldToStage = (wx: number, wz: number): [number, number] => {
      const u = (wx - map.world_min_x) / spanX;
      const v = 1 - (wz - map.world_min_z) / spanZ;
      return [
        Math.max(-stageW * 0.498, Math.min(stageW * 0.498, (u - 0.5) * stageW)),
        Math.max(-stageD * 0.498, Math.min(stageD * 0.498, (v - 0.5) * stageD)),
      ];
    };

    const stageToWorld = (sx: number, sz: number): [number, number] => {
      const u = Math.max(0.005, Math.min(0.995, sx / stageW + 0.5));
      const v = Math.max(0.005, Math.min(0.995, sz / stageD + 0.5));
      return [map.world_min_x + u * spanX, map.world_min_z + (1 - v) * spanZ];
    };

    const sampleGridArray = (arr: number[], sx: number, sz: number, fallback: number): number => {
      if (arr.length < gNx * gNz) return fallback;
      const fx = Math.max(0, Math.min(gNx - 1.001, (sx / stageW + 0.5) * (gNx - 1)));
      const fz = Math.max(0, Math.min(gNz - 1.001, (sz / stageD + 0.5) * (gNz - 1)));
      const ix = Math.floor(fx);
      const iz = Math.floor(fz);
      const tx = fx - ix;
      const tz = fz - iz;
      const h00 = arr[iz * gNx + ix];
      const h10 = arr[iz * gNx + ix + 1];
      const h01 = arr[(iz + 1) * gNx + ix];
      const h11 = arr[(iz + 1) * gNx + ix + 1];
      return (h00 + (h10 - h00) * tx) * (1 - tz) + (h01 + (h11 - h01) * tx) * tz;
    };

    const sampleKind = (sx: number, sz: number): number => {
      if (gKind.length < gNx * gNz) return 0;
      const ix = Math.max(0, Math.min(gNx - 1, Math.round((sx / stageW + 0.5) * (gNx - 1))));
      const iz = Math.max(0, Math.min(gNz - 1, Math.round((sz / stageD + 0.5) * (gNz - 1))));
      return gKind[iz * gNx + ix];
    };

    const sampleHeight = (sx: number, sz: number): number => {
      const base = sampleGridArray(gHeights, sx, sz, 1.4);
      const kind = sampleKind(sx, sz);
      if (kind === 2 && base > 2.2) {
        // Fine 3D crag ridge detail on mountain slopes & peaks
        const crag =
          (1 - Math.abs(Math.sin(sx * 0.42 + sz * 0.31))) * 0.85 +
          (1 - Math.abs(Math.cos(sz * 0.67 - sx * 0.48))) * 0.45;
        return base + crag;
      }
      return base;
    };

    const metersPerStageUnit = spanX / stageW;

    return {
      stageW,
      stageD,
      worldToStage,
      stageToWorld,
      sampleHeight,
      sampleKind,
      metersPerStageUnit,
    };
  }, [map]);

  const rtRef = useRef<{
    avatarCurr: THREE.Vector3;
    avatarYaw: number;
    pathPts: THREE.Vector3[];
    pathIdx: number;
    activeWalk: WalkRequest | null;
    walkSpeedMult: 1 | 2;
    camFocus: THREE.Vector3;
    camGoalFocus: THREE.Vector3;
    followAvatar: boolean;
    yaw: number;
    goalYaw: number;
    pitch: number;
    goalPitch: number;
    dist: number;
    goalDist: number;
    selectedEncId: string;
    selectedBookId: string;
    inOverlay: boolean;
    initializedMapKey: string;
  }>({
    avatarCurr: new THREE.Vector3(0, 1.5, 0),
    avatarYaw: 0,
    pathPts: [],
    pathIdx: 0,
    activeWalk: null,
    walkSpeedMult: 1,
    camFocus: new THREE.Vector3(0, 1.5, 0),
    camGoalFocus: new THREE.Vector3(0, 1.5, 0),
    followAvatar: false,
    yaw: 0,
    goalYaw: 0,
    pitch: 0.82,
    goalPitch: 0.82,
    dist: 54,
    goalDist: 54,
    selectedEncId: '',
    selectedBookId: '',
    inOverlay: false,
    initializedMapKey: '',
  });

  useEffect(() => {
    rtRef.current.walkSpeedMult = walkSpeedMult;
  }, [walkSpeedMult]);

  // Execute A* Ground/Road Walk Request (or instant placement on initial map load)
  useEffect(() => {
    if (!walkRequest) return;
    const rt = rtRef.current;
    const [gx, gz] = terrainModel.worldToStage(walkRequest.destWx, walkRequest.destWz);
    const gy = terrainModel.sampleHeight(gx, gz);

    if (walkRequest.instant || rt.initializedMapKey !== map.map_key) {
      rt.initializedMapKey = map.map_key;
      rt.avatarCurr.set(gx, gy, gz);
      rt.pathPts = [];
      rt.pathIdx = 0;
      rt.activeWalk = null;
      rt.camFocus.set(gx, gy, gz);
      rt.camGoalFocus.set(gx, gy, gz);
      cbRef.current.onWalkProgress(false, 0);
      return;
    }

    const path = findGroundPathStage(
      map.terrain_grid,
      [rt.avatarCurr.x, rt.avatarCurr.z],
      [gx, gz],
      terrainModel.stageW,
      terrainModel.stageD,
      terrainModel.sampleHeight,
    );

    if (path.length <= 1 || Math.hypot(gx - rt.avatarCurr.x, gz - rt.avatarCurr.z) < 0.85) {
      const endPt = path[path.length - 1] || new THREE.Vector3(gx, gy, gz);
      rt.avatarCurr.copy(endPt);
      rt.pathPts = [];
      rt.pathIdx = 0;
      rt.activeWalk = null;
      cbRef.current.onWalkProgress(false, 0);
      const [fwx, fwz] = terrainModel.stageToWorld(endPt.x, endPt.z);
      cbRef.current.onWalkArrived(walkRequest, fwx, fwz);
      return;
    }

    rt.pathPts = path;
    rt.pathIdx = 1;
    rt.activeWalk = walkRequest;
    rt.followAvatar = true;
  }, [walkRequest, map, terrainModel]);

  // "Tới đích ngay" button skips remaining walk along the road
  useEffect(() => {
    if (!skipWalkTick) return;
    const rt = rtRef.current;
    if (!rt.activeWalk || rt.pathPts.length === 0) return;
    const endPt = rt.pathPts[rt.pathPts.length - 1];
    const doneReq = rt.activeWalk;
    rt.avatarCurr.copy(endPt);
    rt.camGoalFocus.set(endPt.x, endPt.y, endPt.z);
    rt.pathPts = [];
    rt.pathIdx = 0;
    rt.activeWalk = null;
    rt.followAvatar = false;
    cbRef.current.onWalkProgress(false, 0);
    const [fwx, fwz] = terrainModel.stageToWorld(endPt.x, endPt.z);
    cbRef.current.onWalkArrived(doneReq, fwx, fwz);
  }, [skipWalkTick, terrainModel]);

  // Zoom-aware clustering for nearby NPCs & Books (e.g. Withers + Dank Crypt book -> ×2, Grove -> ×3/×4)
  const clusters = useMemo(
    () =>
      buildMapPinClusters({
        map,
        encounters,
        books,
        showBooks,
        radiusStage: Math.max(1.4, camDistBucket * 0.105),
        zWeight: 0.8,
      }),
    [map, encounters, books, showBooks, camDistBucket],
  );

  const clustersRef = useRef<MapPinCluster[]>(clusters);
  clustersRef.current = clusters;

  const clusterAnchorsRef = useRef<Map<string, THREE.Vector3>>(new Map());
  useEffect(() => {
    const nextAnchors = new Map<string, THREE.Vector3>();
    for (const cl of clusters) {
      const yOff = cl.leadEnc ? 0.1 : 1.05;
      nextAnchors.set(
        cl.clusterId,
        new THREE.Vector3(cl.stageX, terrainModel.sampleHeight(cl.stageX, cl.stageZ) + yOff, cl.stageZ),
      );
    }
    clusterAnchorsRef.current = nextAnchors;
  }, [clusters, terrainModel]);

  useEffect(() => {
    setOpenCluster(null);
  }, [map.map_key]);

  const activeOpenCluster = useMemo(() => {
    if (!openCluster || inDialog || inBookReader) return null;
    const exact = clusters.find((c) => c.clusterId === openCluster.clusterId && c.items.length >= 2);
    if (exact) return exact;
    return (
      clusters.find(
        (c) => c.items.length >= 2 && c.items.some((it) => `cluster:${it.key}` === openCluster.clusterId),
      ) || null
    );
  }, [openCluster, clusters, inDialog, inBookReader]);

  const handleToggleClusterPopover = (clusterId: string, ev: React.MouseEvent<HTMLElement>) => {
    ev.stopPropagation();
    const hostRect = containerRef.current?.getBoundingClientRect();
    const btnRect = ev.currentTarget.getBoundingClientRect();
    const x = hostRect ? btnRect.left - hostRect.left + btnRect.width / 2 : 200;
    const y = hostRect ? btnRect.top - hostRect.top + btnRect.height / 2 : 200;
    const w = hostRect ? hostRect.width : 800;
    const h = hostRect ? hostRect.height : 600;
    setOpenCluster((prev) => (prev?.clusterId === clusterId ? null : { clusterId, x, y, w, h }));
  };

  useEffect(() => {
    const rt = rtRef.current;
    rt.selectedEncId = selectedEnc?.encounter_id || '';
    rt.selectedBookId = selectedBook?.book_id || '';
    rt.inOverlay = inDialog || inBookReader;
    if (inDialog || inBookReader) {
      setOpenCluster(null);
    }
    if (inDialog && selectedEnc) {
      const [nx, nz] = terrainModel.worldToStage(selectedEnc.world_x, selectedEnc.world_z);
      const midX = (rt.avatarCurr.x + nx) * 0.5;
      const midZ = (rt.avatarCurr.z + nz) * 0.5 + 2.2;
      rt.camGoalFocus.set(midX, terrainModel.sampleHeight(midX, midZ), midZ);
      rt.goalPitch = 0.68;
      rt.goalDist = 24;
      syncZoomBucket(24);
    } else if (!inDialog && !inBookReader && rt.goalDist < 28) {
      rt.goalPitch = 0.82;
      rt.goalDist = 52;
      syncZoomBucket(52);
    }
  }, [selectedEnc, selectedBook, inDialog, inBookReader, terrainModel]);

  useEffect(() => {
    if (!cameraPresetTick.n) return;
    const rt = rtRef.current;
    rt.followAvatar = false;
    setOpenCluster(null);
    if (cameraPresetTick.kind === 'top') {
      rt.goalYaw = 0;
      rt.goalPitch = 1.44;
      rt.goalDist = 72;
      syncZoomBucket(72);
    } else if (cameraPresetTick.kind === 'rotateL') {
      rt.goalYaw -= Math.PI / 4;
    } else if (cameraPresetTick.kind === 'rotateR') {
      rt.goalYaw += Math.PI / 4;
    } else {
      rt.goalYaw = 0;
      rt.goalPitch = 0.8;
      rt.goalDist = 52;
      syncZoomBucket(52);
      rt.camGoalFocus.set(rt.avatarCurr.x, rt.avatarCurr.y, rt.avatarCurr.z);
    }
  }, [cameraPresetTick]);

  // Main WebGL 3D Mountainous World + Real BG3 Act Map + 3D Books & Explorer Pawn
  useEffect(() => {
    const container = containerRef.current;
    if (!container) return;

    const palette = getPalette(map.map_key);
    const { stageW, stageD } = terrainModel;
    const isCampNight = map.map_key === 'CAMP_Main_A' && campNightMode;

    const scene = new THREE.Scene();
    scene.background = new THREE.Color(isCampNight ? 0x060814 : palette.sky);
    scene.fog = new THREE.FogExp2(isCampNight ? 0x090c1c : palette.fog, isCampNight ? 0.0038 : 0.0028);

    const w0 = Math.max(320, container.clientWidth);
    const h0 = Math.max(280, container.clientHeight);
    const camera = new THREE.PerspectiveCamera(42, w0 / h0, 0.5, 360);

    const renderer = new THREE.WebGLRenderer({ antialias: true, powerPreference: 'high-performance' });
    renderer.setSize(w0, h0);
    renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
    renderer.shadowMap.enabled = true;
    renderer.shadowMap.type = THREE.PCFSoftShadowMap;
    renderer.outputColorSpace = THREE.SRGBColorSpace;
    container.innerHTML = '';
    container.appendChild(renderer.domElement);

    const disposables: { dispose: () => void }[] = [];
    const track = <T extends { dispose: () => void }>(obj: T): T => {
      disposables.push(obj);
      return obj;
    };

    // Crisp sunlight + sky hemisphere light (or deep moonlit night + crackling orange campfire light in Camp Night Mode!)
    const hemi = new THREE.HemisphereLight(
      isCampNight ? 0x6b82c4 : 0xfffaf0,
      isCampNight ? 0x12101f : 0x38304c,
      isCampNight ? 0.62 : 1.72,
    );
    scene.add(hemi);

    const sun = new THREE.DirectionalLight(isCampNight ? 0x8aa8ff : 0xffebd0, isCampNight ? 0.52 : 1.55);
    sun.position.set(-42, 68, 38);
    sun.castShadow = true;
    sun.shadow.mapSize.set(1024, 1024);
    sun.shadow.camera.left = -75;
    sun.shadow.camera.right = 75;
    sun.shadow.camera.top = 75;
    sun.shadow.camera.bottom = -75;
    sun.shadow.camera.near = 10;
    sun.shadow.camera.far = 190;
    sun.shadow.bias = -0.0008;
    scene.add(sun);

    // 1. High-Density 3D Sculpted Terrain Mesh (with 3D mountains, valleys, cliffs & river basins)
    const terrainGeo = track(new THREE.PlaneGeometry(stageW, stageD, MESH_NX, MESH_NZ));
    terrainGeo.rotateX(-Math.PI / 2);
    const tPos = terrainGeo.attributes.position;
    const vColors = new Float32Array(tPos.count * 3);

    const colWhite = new THREE.Color(0xffffff);
    const colDark = new THREE.Color(palette.rockDark);
    const colMid = new THREE.Color(palette.rockMid);
    const colPeak = new THREE.Color(palette.rockPeak);
    const cWork = new THREE.Color();

    for (let i = 0; i < tPos.count; i++) {
      const vx = tPos.getX(i);
      const vz = tPos.getZ(i);
      const vy = terrainModel.sampleHeight(vx, vz);
      tPos.setY(i, vy);

      const kind = terrainModel.sampleKind(vx, vz);
      if (kind === 2) {
        // 3D Mountain rock elevation gradient (dark valley -> granite cliff -> snow/obsidian peak)
        const t = Math.max(0, Math.min(1, (vy - 1.5) / 8.5));
        if (t < 0.55) cWork.copy(colDark).lerp(colMid, t / 0.55);
        else cWork.copy(colMid).lerp(colPeak, (t - 0.55) / 0.45);
      } else if (kind === 1 && vy < 0.25) {
        cWork.copy(colDark).multiplyScalar(0.72);
      } else {
        // Keep real BG3 Act map texture 100% pure vivid white-multiplied color!
        cWork.copy(colWhite);
      }
      vColors[i * 3] = cWork.r;
      vColors[i * 3 + 1] = cWork.g;
      vColors[i * 3 + 2] = cWork.b;
    }
    terrainGeo.setAttribute('color', new THREE.BufferAttribute(vColors, 3));
    terrainGeo.computeVertexNormals();

    // Initial procedural rock fallback texture (replaced by a brand-new WebGL2 texture once real BG3 map PNG loads!)
    const rockCanvas = document.createElement('canvas');
    rockCanvas.width = 512;
    rockCanvas.height = 512;
    const rCtx = rockCanvas.getContext('2d')!;
    rCtx.fillStyle = palette.rockMid;
    rCtx.fillRect(0, 0, 512, 512);
    for (let s = 0; s < 900; s++) {
      const rx = (s * 7919) % 512;
      const ry = (s * 6271) % 512;
      rCtx.fillStyle = s % 3 === 0 ? 'rgba(255,255,255,0.07)' : 'rgba(0,0,0,0.11)';
      rCtx.fillRect(rx, ry, 10 + (s % 20), 8 + ((s * 3) % 16));
    }

    const fallbackTex = track(new THREE.CanvasTexture(rockCanvas));
    fallbackTex.colorSpace = THREE.SRGBColorSpace;

    const terrainMat = track(
      new THREE.MeshStandardMaterial({
        map: fallbackTex,
        vertexColors: true,
        roughness: 0.84,
        metalness: 0.04,
      }),
    );

    let alive = true;
    if (map.image_url) {
      const img = new Image();
      if (/^https?:\/\//i.test(map.image_url)) {
        img.crossOrigin = 'anonymous';
      }
      img.onload = () => {
        if (!alive) return;
        const maxDim = 2048;
        const scale = Math.min(1, maxDim / Math.max(1, img.naturalWidth, img.naturalHeight));
        const cw = Math.max(512, Math.round(img.naturalWidth * scale));
        const ch = Math.max(512, Math.round(img.naturalHeight * scale));

        // IMPORTANT: Create a brand-new canvas + THREE.CanvasTexture so WebGL2 allocates fresh texStorage2D(cw, ch)!
        const mapCanvas = document.createElement('canvas');
        mapCanvas.width = cw;
        mapCanvas.height = ch;
        const ctx2 = mapCanvas.getContext('2d')!;

        if (map.map_key === 'TUT_Avernus_C') {
          ctx2.fillStyle = '#220b11';
          ctx2.fillRect(0, 0, cw, ch);
        } else {
          // Neutral granite rock grain under transparent off-map 3D mountain peaks
          ctx2.fillStyle = '#c6c0b6';
          ctx2.fillRect(0, 0, cw, ch);
          for (let s = 0; s < 3600; s++) {
            const rx = (s * 7919) % cw;
            const ry = (s * 6271) % ch;
            ctx2.fillStyle = s % 2 === 0 ? 'rgba(255,255,255,0.12)' : 'rgba(20,16,24,0.16)';
            ctx2.fillRect(rx, ry, 12 + (s % 26), 9 + ((s * 5) % 20));
          }
        }

        // Drape the actual in-game BG3 Act map PNG at 100% sharp resolution!
        ctx2.drawImage(img, 0, 0, cw, ch);

        const loadedTex = track(new THREE.CanvasTexture(mapCanvas));
        loadedTex.colorSpace = THREE.SRGBColorSpace;
        loadedTex.anisotropy = Math.min(16, renderer.capabilities.getMaxAnisotropy());
        loadedTex.generateMipmaps = true;
        loadedTex.minFilter = THREE.LinearMipmapLinearFilter;
        loadedTex.magFilter = THREE.LinearFilter;
        loadedTex.needsUpdate = true;

        terrainMat.map = loadedTex;
        terrainMat.emissive = new THREE.Color(isCampNight ? 0x9db4e8 : 0xffffff);
        terrainMat.emissiveMap = loadedTex;
        terrainMat.emissiveIntensity = isCampNight ? 0.16 : 0.28;
        terrainMat.needsUpdate = true;
      };
      img.onerror = (err) => {
        console.warn('[TacticalArena3D] Failed to load map texture:', map.image_url, err);
      };
      img.src = map.image_url;
    }

    const terrainMesh = new THREE.Mesh(terrainGeo, terrainMat);
    terrainMesh.receiveShadow = true;
    terrainMesh.castShadow = true;
    scene.add(terrainMesh);

    // 3. Shimmering 3D Water / Harbour / Avernus Hellfire Sea Plane in river gorges & coasts
    const waterGeo = track(new THREE.PlaneGeometry(stageW + 10, stageD + 10, 32, 24));
    waterGeo.rotateX(-Math.PI / 2);
    const waterMat = track(
      new THREE.MeshStandardMaterial({
        color: palette.waterHex,
        emissive: palette.waterEmissive,
        transparent: true,
        opacity: palette.waterOpacity,
        roughness: 0.22,
        metalness: 0.55,
      }),
    );
    const waterMesh = new THREE.Mesh(waterGeo, waterMat);
    waterMesh.position.y = map.map_key === 'TUT_Avernus_C' ? -0.95 : -0.16;
    scene.add(waterMesh);

    // Dark carved diorama pedestal rim
    const rimGeo = track(new THREE.BoxGeometry(stageW + 1.6, 2.4, stageD + 1.6));
    const rimMat = track(new THREE.MeshStandardMaterial({ color: 0x161221, roughness: 0.7, metalness: 0.25 }));
    const rimMesh = new THREE.Mesh(rimGeo, rimMat);
    rimMesh.position.y = -1.95;
    scene.add(rimMesh);

    // 3b. Warm Crackling 3D Campfire & PointLight on CAMP_Main_A!
    let campfireFlameOuter: THREE.Mesh | null = null;
    let campfireFlameInner: THREE.Mesh | null = null;
    let campfireLight: THREE.PointLight | null = null;
    if (map.map_key === 'CAMP_Main_A') {
      const [fx, fz] = terrainModel.worldToStage(-10.4, -7.5);
      const fy = terrainModel.sampleHeight(fx, fz);
      const fireGrp = new THREE.Group();
      fireGrp.position.set(fx, fy, fz);

      const logGeo = track(new THREE.CylinderGeometry(0.12, 0.14, 1.45, 8));
      logGeo.rotateZ(Math.PI / 2);
      const logMat = track(new THREE.MeshStandardMaterial({ color: 0x4a2c18, roughness: 0.9 }));
      for (let li = 0; li < 3; li++) {
        const lg = new THREE.Mesh(logGeo, logMat);
        lg.position.y = 0.14;
        lg.rotation.y = (li * Math.PI) / 3;
        fireGrp.add(lg);
      }

      const outerGeo = track(new THREE.ConeGeometry(0.55, 1.55, 9));
      const outerMat = track(
        new THREE.MeshBasicMaterial({ color: 0xf97316, transparent: true, opacity: 0.88 }),
      );
      campfireFlameOuter = new THREE.Mesh(outerGeo, outerMat);
      campfireFlameOuter.position.y = 0.85;
      fireGrp.add(campfireFlameOuter);

      const innerGeo = track(new THREE.ConeGeometry(0.32, 1.05, 8));
      const innerMat = track(
        new THREE.MeshBasicMaterial({ color: 0xfef08a, transparent: true, opacity: 0.95 }),
      );
      campfireFlameInner = new THREE.Mesh(innerGeo, innerMat);
      campfireFlameInner.position.y = 0.68;
      fireGrp.add(campfireFlameInner);

      campfireLight = new THREE.PointLight(0xff8c2b, isCampNight ? 48 : 18, isCampNight ? 52 : 28, 1.35);
      campfireLight.position.set(fx, fy + 2.4, fz);
      scene.add(campfireLight);
      scene.add(fireGrp);
    }

    // 4. 3D Collectible Books, Scrolls & Eldritch Tablets Resting on the Terrain!
    const bookPedestalGeo = track(new THREE.CylinderGeometry(0.42, 0.54, 0.22, 16));
    const bookCoverGeo = track(new THREE.BoxGeometry(0.76, 0.14, 0.96));
    const bookPagesGeo = track(new THREE.BoxGeometry(0.68, 0.11, 0.88));
    const scrollCylGeo = track(new THREE.CylinderGeometry(0.14, 0.14, 0.88, 12));
    scrollCylGeo.rotateZ(Math.PI / 2);
    const tabletGeo = track(new THREE.OctahedronGeometry(0.52, 0));
    const bookAuraGeo = track(new THREE.RingGeometry(0.58, 0.78, 24));
    bookAuraGeo.rotateX(-Math.PI / 2);

    const pedestalMat = track(new THREE.MeshStandardMaterial({ color: 0x2c2438, roughness: 0.6, metalness: 0.3 }));
    const coverLeatherMat = track(new THREE.MeshStandardMaterial({ color: 0x7c2d12, roughness: 0.5, metalness: 0.2 }));
    const coverGoldMat = track(new THREE.MeshStandardMaterial({ color: 0xd97706, emissive: 0x451a03, roughness: 0.35, metalness: 0.5 }));
    const pagesMat = track(new THREE.MeshStandardMaterial({ color: 0xfef3c7, roughness: 0.7 }));
    const tabletMat = track(new THREE.MeshStandardMaterial({ color: 0xa855f7, emissive: 0x581c87, roughness: 0.25, metalness: 0.4 }));
    const goldAuraMat = track(
      new THREE.MeshBasicMaterial({ color: 0xfbbf24, transparent: true, opacity: 0.8, side: THREE.DoubleSide }),
    );
    const collectedAuraMat = track(
      new THREE.MeshBasicMaterial({ color: 0x34d399, transparent: true, opacity: 0.45, side: THREE.DoubleSide }),
    );

    const bookMeshes: { book: MapBook; group: THREE.Group; SpinObj: THREE.Object3D; baseY: number }[] = [];
    const pickableObjects: THREE.Object3D[] = [terrainMesh];

    if (showBooks) {
      for (const bk of books) {
        const [bx, bz] = terrainModel.worldToStage(bk.world_x, bk.world_z);
        const by = terrainModel.sampleHeight(bx, bz);
        const isDone = collectedBookIds.has(bk.book_id);

        const grp = new THREE.Group();
        grp.position.set(bx, by, bz);
        grp.userData = { kind: 'book', book: bk };

        const ped = new THREE.Mesh(bookPedestalGeo, pedestalMat);
        ped.position.y = 0.11;
        ped.castShadow = true;
        grp.add(ped);

        const aura = new THREE.Mesh(bookAuraGeo, isDone ? collectedAuraMat : goldAuraMat);
        aura.position.y = 0.06;
        grp.add(aura);

        let spinTarget: THREE.Object3D;
        if (bk.book_kind === 'tablet') {
          const tab = new THREE.Mesh(tabletGeo, tabletMat);
          tab.scale.set(0.95, 1.35, 0.35);
          tab.position.y = 0.85;
          tab.castShadow = true;
          grp.add(tab);
          spinTarget = tab;
        } else if (bk.book_kind === 'scroll' || bk.book_kind === 'letter') {
          const sc = new THREE.Mesh(scrollCylGeo, pagesMat);
          sc.position.y = 0.56;
          sc.rotation.y = 0.5;
          sc.castShadow = true;
          grp.add(sc);
          spinTarget = sc;
        } else {
          const tomePivot = new THREE.Group();
          tomePivot.position.y = 0.58;
          tomePivot.rotation.x = -0.35;
          const cov = new THREE.Mesh(bookCoverGeo, bk.book_kind === 'journal' ? coverGoldMat : coverLeatherMat);
          cov.castShadow = true;
          const pg = new THREE.Mesh(bookPagesGeo, pagesMat);
          pg.position.set(0.03, 0.04, 0);
          tomePivot.add(cov, pg);
          grp.add(tomePivot);
          spinTarget = tomePivot;
        }

        grp.traverse((ch) => {
          ch.userData = { kind: 'book', book: bk };
        });
        scene.add(grp);
        pickableObjects.push(grp);
        bookMeshes.push({ book: bk, group: grp, SpinObj: spinTarget, baseY: by });
      }
    }

    // 5. NPC Ground Rings
    const npcDiscGeo = track(new THREE.RingGeometry(0.52, 0.82, 28));
    npcDiscGeo.rotateX(-Math.PI / 2);
    for (const enc of encounters) {
      const [sx, sz] = terrainModel.worldToStage(enc.world_x, enc.world_z);
      const sy = terrainModel.sampleHeight(sx, sz);
      const hex = TYPE_RING_COLOR[enc.encounter_type] || '#D4AF6A';
      const dMat = track(
        new THREE.MeshBasicMaterial({
          color: new THREE.Color(hex),
          transparent: true,
          opacity: enc.is_curated ? 0.85 : 0.45,
          side: THREE.DoubleSide,
        }),
      );
      const disc = new THREE.Mesh(npcDiscGeo, dMat);
      disc.scale.setScalar(enc.is_curated ? 1.15 : 0.78);
      disc.position.set(sx, sy + 0.08, sz);
      scene.add(disc);
    }

    // 5b. Official Act Starting Point Beacon Ring + Flag Pillar
    if (startCoord) {
      const [stx, stz] = terrainModel.worldToStage(startCoord.x, startCoord.z);
      const sty = terrainModel.sampleHeight(stx, stz);
      const startRingGeo = track(new THREE.RingGeometry(0.95, 1.28, 36));
      startRingGeo.rotateX(-Math.PI / 2);
      const startRingMat = track(
        new THREE.MeshBasicMaterial({
          color: 0x2dd4bf,
          transparent: true,
          opacity: 0.72,
          side: THREE.DoubleSide,
        }),
      );
      const startRing = new THREE.Mesh(startRingGeo, startRingMat);
      startRing.position.set(stx, sty + 0.06, stz);
      scene.add(startRing);

      const poleGeo = track(new THREE.CylinderGeometry(0.05, 0.06, 2.1, 8));
      const poleMat = track(new THREE.MeshStandardMaterial({ color: 0x99f6e4, roughness: 0.3, metalness: 0.4 }));
      const pole = new THREE.Mesh(poleGeo, poleMat);
      pole.position.set(stx + 0.95, sty + 1.05, stz - 0.35);
      scene.add(pole);

      const pennantGeo = track(new THREE.ConeGeometry(0.32, 0.75, 3));
      pennantGeo.rotateZ(-Math.PI / 2);
      const pennantMat = track(
        new THREE.MeshStandardMaterial({ color: 0x14b8a6, emissive: 0x0d9488, emissiveIntensity: 0.55 }),
      );
      const pennant = new THREE.Mesh(pennantGeo, pennantMat);
      pennant.position.set(stx + 1.32, sty + 1.85, stz - 0.35);
      scene.add(pennant);
    }

    // 6. 3D Adventurer Player Character Pawn + Directional Facing Arrow + Ground Footstep Breadcrumbs
    const playerGroup = new THREE.Group();
    const pRingGeo = track(new THREE.RingGeometry(0.62, 0.92, 32));
    pRingGeo.rotateX(-Math.PI / 2);
    const pRingMat = track(
      new THREE.MeshBasicMaterial({ color: 0x34d399, transparent: true, opacity: 0.95, side: THREE.DoubleSide }),
    );
    const pRing = new THREE.Mesh(pRingGeo, pRingMat);
    pRing.position.y = 0.07;
    playerGroup.add(pRing);

    const pBodyGeo = track(new THREE.CylinderGeometry(0.24, 0.46, 1.15, 16));
    const pBodyMat = track(
      new THREE.MeshStandardMaterial({ color: playerPreset.pawnColorHex, roughness: 0.4, metalness: 0.25 }),
    );
    const pBody = new THREE.Mesh(pBodyGeo, pBodyMat);
    pBody.position.y = 0.62;
    pBody.castShadow = true;
    playerGroup.add(pBody);

    const pHeadGeo = track(new THREE.SphereGeometry(0.28, 16, 12));
    const pHeadMat = track(new THREE.MeshStandardMaterial({ color: 0xfef3c7, roughness: 0.35 }));
    const pHead = new THREE.Mesh(pHeadGeo, pHeadMat);
    pHead.position.y = 1.36;
    pHead.castShadow = true;
    playerGroup.add(pHead);

    // Golden facing direction chevron on ground ring
    const dirConeGeo = track(new THREE.ConeGeometry(0.22, 0.48, 4));
    dirConeGeo.rotateX(Math.PI / 2);
    const dirConeMat = track(new THREE.MeshBasicMaterial({ color: 0xfde68a }));
    const dirCone = new THREE.Mesh(dirConeGeo, dirConeMat);
    dirCone.position.set(0, 0.12, 0.85);
    playerGroup.add(dirCone);

    scene.add(playerGroup);

    // Instanced 3D Ground Footstep Path Dots (shows the real road route ahead!)
    const dotGeo = track(new THREE.CylinderGeometry(0.22, 0.26, 0.09, 12));
    const dotMat = track(new THREE.MeshBasicMaterial({ color: 0xfcd34d, transparent: true, opacity: 0.9 }));
    const pathDots = new THREE.InstancedMesh(dotGeo, dotMat, MAX_PATH_DOTS);
    pathDots.count = 0;
    pathDots.frustumCulled = false;
    scene.add(pathDots);

    // Destination beacon ring
    const destRingGeo = track(new THREE.RingGeometry(0.45, 0.72, 28));
    destRingGeo.rotateX(-Math.PI / 2);
    const destRingMat = track(
      new THREE.MeshBasicMaterial({ color: 0xfacc15, transparent: true, opacity: 0.9, side: THREE.DoubleSide }),
    );
    const destRing = new THREE.Mesh(destRingGeo, destRingMat);
    destRing.visible = false;
    scene.add(destRing);

    // Mouse Controls: Left-drag = pan tabletop; Left-click = walk by ground road; Click 3D Book = walk & pick up; Right-drag = orbit/tilt 3D mountains
    const raycaster = new THREE.Raycaster();
    const ndc = new THREE.Vector2();
    let drag: {
      button: number;
      x0: number;
      y0: number;
      lx: number;
      ly: number;
      yaw0: number;
      pitch0: number;
      moved: boolean;
    } | null = null;
    let lastBookClickId = '';
    let lastBookClickAt = 0;

    const onMouseDown = (ev: MouseEvent) => {
      drag = {
        button: ev.button,
        x0: ev.clientX,
        y0: ev.clientY,
        lx: ev.clientX,
        ly: ev.clientY,
        yaw0: rtRef.current.goalYaw,
        pitch0: rtRef.current.goalPitch,
        moved: false,
      };
    };

    const onMouseMove = (ev: MouseEvent) => {
      if (!drag) return;
      if (Math.hypot(ev.clientX - drag.x0, ev.clientY - drag.y0) > 5) {
        if (!drag.moved) {
          drag.moved = true;
          setOpenCluster(null);
        }
      }

      const rt = rtRef.current;
      const dx = ev.clientX - drag.lx;
      const dy = ev.clientY - drag.ly;
      drag.lx = ev.clientX;
      drag.ly = ev.clientY;

      if (drag.button === 0 && drag.moved) {
        rt.followAvatar = false;
        const panScale = rt.dist * 0.0016;
        const cosY = Math.cos(rt.yaw);
        const sinY = Math.sin(rt.yaw);
        const moveRight = -dx * panScale;
        const moveFwd = (-dy * panScale) / Math.max(0.32, Math.sin(rt.pitch));
        rt.camGoalFocus.x = Math.max(
          -stageW * 0.48,
          Math.min(stageW * 0.48, rt.camGoalFocus.x + moveRight * cosY + moveFwd * sinY),
        );
        rt.camGoalFocus.z = Math.max(
          -stageD * 0.48,
          Math.min(stageD * 0.48, rt.camGoalFocus.z - moveRight * sinY + moveFwd * cosY),
        );
        rt.camGoalFocus.y = terrainModel.sampleHeight(rt.camGoalFocus.x, rt.camGoalFocus.z);
      } else if (drag.button === 2 || drag.button === 1) {
        rt.goalYaw = drag.yaw0 - (ev.clientX - drag.x0) * 0.007;
        rt.goalPitch = Math.max(0.32, Math.min(1.48, drag.pitch0 + (ev.clientY - drag.y0) * 0.0055));
      }
    };

    const onMouseUp = (ev: MouseEvent) => {
      const d = drag;
      drag = null;
      if (!d || d.button !== 0 || d.moved) return;
      const rect = renderer.domElement.getBoundingClientRect();
      ndc.x = ((ev.clientX - rect.left) / rect.width) * 2 - 1;
      ndc.y = -((ev.clientY - rect.top) / rect.height) * 2 + 1;
      raycaster.setFromCamera(ndc, camera);
      const hits = raycaster.intersectObjects(pickableObjects, true);
      if (hits.length === 0) return;

      const bookHit = hits.find((h) => h.object.userData?.kind === 'book');
      if (bookHit) {
        const bk = bookHit.object.userData.book as MapBook;
        const parentCluster = clustersRef.current.find(
          (c) => c.items.length >= 2 && c.bookItems.some((b) => b.book_id === bk.book_id),
        );
        if (parentCluster) {
          setOpenCluster({
            clusterId: parentCluster.clusterId,
            x: ev.clientX - rect.left,
            y: ev.clientY - rect.top,
            w: rect.width,
            h: rect.height,
          });
          return;
        }
        const now = performance.now();
        const isDbl = lastBookClickId === bk.book_id && now - lastBookClickAt < 500;
        lastBookClickId = bk.book_id;
        lastBookClickAt = now;
        cbRef.current.onSelectBook(bk, isDbl);
        return;
      }

      const groundHit = hits.find((h) => h.object === terrainMesh);
      if (groundHit) {
        setOpenCluster(null);
        const [wx, wz] = terrainModel.stageToWorld(groundHit.point.x, groundHit.point.z);
        cbRef.current.onGroundClick(wx, wz);
      }
    };

    const onWheel = (ev: WheelEvent) => {
      ev.preventDefault();
      const rt = rtRef.current;
      rt.goalDist = Math.max(14, Math.min(105, rt.goalDist + (ev.deltaY > 0 ? 4.4 : -4.4)));
      syncZoomBucket(rt.goalDist);
      setOpenCluster(null);
    };

    const onContextMenu = (ev: MouseEvent) => ev.preventDefault();

    const dom = renderer.domElement;
    dom.addEventListener('mousedown', onMouseDown);
    window.addEventListener('mousemove', onMouseMove);
    window.addEventListener('mouseup', onMouseUp);
    dom.addEventListener('wheel', onWheel, { passive: false });
    dom.addEventListener('contextmenu', onContextMenu);

    const onResize = () => {
      if (!container) return;
      const nw = Math.max(320, container.clientWidth);
      const nh = Math.max(280, container.clientHeight);
      camera.aspect = nw / nh;
      camera.updateProjectionMatrix();
      renderer.setSize(nw, nh);
    };
    const ro = new ResizeObserver(onResize);
    ro.observe(container);

    // Precompute exact 3D ground anchors for Subregions (cluster anchors update dynamically via clusterAnchorsRef)
    const subAnchors = new Map<string, THREE.Vector3>();
    map.subregions.forEach((sr) => {
      const [sx, sz] = terrainModel.worldToStage(sr.x, sr.z);
      subAnchors.set(sr.id, new THREE.Vector3(sx, terrainModel.sampleHeight(sx, sz) + 0.35, sz));
    });

    let raf = 0;
    let prevNow = performance.now();
    let progressTimer = 0;
    const projVec = new THREE.Vector3();
    const playerLabelAnchor = new THREE.Vector3();
    const dummyMat4 = new THREE.Matrix4();

    const tick = (now: number) => {
      raf = requestAnimationFrame(tick);
      const dt = Math.min(0.05, Math.max(0.001, (now - prevNow) / 1000));
      prevNow = now;
      const rt = rtRef.current;

      // Gentle water shimmer, 3D book idle gleam & crackling 3D campfire flicker
      waterMesh.position.y = (map.map_key === 'TUT_Avernus_C' ? -0.95 : -0.16) + Math.sin(now * 0.0018) * 0.04;
      for (let i = 0; i < bookMeshes.length; i++) {
        const bm = bookMeshes[i];
        bm.SpinObj.rotation.y = now * 0.0012 + i;
      }
      if (campfireFlameOuter && campfireFlameInner && campfireLight) {
        const flick = 1 + Math.sin(now * 0.017) * 0.12 + Math.cos(now * 0.029) * 0.08;
        campfireFlameOuter.scale.set(1 + Math.cos(now * 0.014) * 0.08, flick, 1 + Math.sin(now * 0.014) * 0.08);
        campfireFlameInner.scale.set(1, 0.92 + Math.sin(now * 0.023) * 0.18, 1);
        campfireLight.intensity = (isCampNight ? 46 : 18) * flick;
      }

      // Natural RPG Ground Walking along A* Road Waypoints (calm ~5.0 stage units/sec at 1x!)
      let strideBob = 0;
      if (rt.pathPts.length > 0 && rt.pathIdx < rt.pathPts.length) {
        const baseWalkSpeed = 5.0 * rt.walkSpeedMult;
        let moveBudget = baseWalkSpeed * dt;

        while (moveBudget > 0 && rt.pathIdx < rt.pathPts.length) {
          const wp = rt.pathPts[rt.pathIdx];
          const dx = wp.x - rt.avatarCurr.x;
          const dz = wp.z - rt.avatarCurr.z;
          const segDist = Math.hypot(dx, dz);
          if (segDist > 0.005) {
            rt.avatarYaw = Math.atan2(dx, dz);
          }
          if (segDist <= moveBudget) {
            rt.avatarCurr.copy(wp);
            moveBudget -= segDist;
            rt.pathIdx++;
          } else {
            rt.avatarCurr.x += (dx / segDist) * moveBudget;
            rt.avatarCurr.z += (dz / segDist) * moveBudget;
            rt.avatarCurr.y = terrainModel.sampleHeight(rt.avatarCurr.x, rt.avatarCurr.z);
            moveBudget = 0;
          }
        }

        strideBob = Math.abs(Math.sin(now * 0.0095 * rt.walkSpeedMult)) * 0.16;
        if (rt.followAvatar && !rt.inOverlay) {
          rt.camGoalFocus.set(rt.avatarCurr.x, rt.avatarCurr.y, rt.avatarCurr.z);
        }

        // Update 3D ground road breadcrumb dots ahead of character
        let dotCount = 0;
        let remStageDist = 0;
        let prevPt = rt.avatarCurr;
        for (let pi = rt.pathIdx; pi < rt.pathPts.length; pi++) {
          const pt = rt.pathPts[pi];
          remStageDist += Math.hypot(pt.x - prevPt.x, pt.z - prevPt.z);
          prevPt = pt;
          if ((pi - rt.pathIdx) % 2 === 0 && dotCount < MAX_PATH_DOTS) {
            dummyMat4.makeTranslation(pt.x, pt.y + 0.11, pt.z);
            pathDots.setMatrixAt(dotCount, dummyMat4);
            dotCount++;
          }
        }
        pathDots.count = dotCount;
        pathDots.instanceMatrix.needsUpdate = true;

        const endGoal = rt.pathPts[rt.pathPts.length - 1];
        destRing.visible = true;
        destRing.position.set(endGoal.x, endGoal.y + 0.12, endGoal.z);
        destRing.scale.setScalar(1 + Math.sin(now * 0.007) * 0.16);

        progressTimer += dt;
        if (progressTimer >= 0.16) {
          progressTimer = 0;
          cbRef.current.onWalkProgress(true, Math.max(1, Math.round(remStageDist * terrainModel.metersPerStageUnit)));
        }

        // Arrived at road destination!
        if (rt.pathIdx >= rt.pathPts.length) {
          const finishedReq = rt.activeWalk;
          rt.pathPts = [];
          rt.pathIdx = 0;
          rt.activeWalk = null;
          rt.followAvatar = false;
          pathDots.count = 0;
          destRing.visible = false;
          cbRef.current.onWalkProgress(false, 0);
          if (finishedReq) {
            const [fwx, fwz] = terrainModel.stageToWorld(rt.avatarCurr.x, rt.avatarCurr.z);
            cbRef.current.onWalkArrived(finishedReq, fwx, fwz);
          }
        }
      } else {
        pathDots.count = 0;
        destRing.visible = false;
        rt.avatarCurr.y = terrainModel.sampleHeight(rt.avatarCurr.x, rt.avatarCurr.z);
      }

      playerGroup.position.set(rt.avatarCurr.x, rt.avatarCurr.y, rt.avatarCurr.z);
      playerGroup.rotation.y = rt.avatarYaw;
      pBody.position.y = 0.62 + strideBob;
      pHead.position.y = 1.36 + strideBob;

      // Smooth camera orbit & follow
      const k = 1 - Math.exp(-7.5 * dt);
      rt.yaw += (rt.goalYaw - rt.yaw) * k;
      rt.pitch += (rt.goalPitch - rt.pitch) * k;
      rt.dist += (rt.goalDist - rt.dist) * k;
      rt.camFocus.lerp(rt.camGoalFocus, k);

      const hDist = Math.cos(rt.pitch) * rt.dist;
      const vDist = Math.sin(rt.pitch) * rt.dist;
      camera.position.set(
        rt.camFocus.x + Math.sin(rt.yaw) * hDist,
        rt.camFocus.y + vDist,
        rt.camFocus.z + Math.cos(rt.yaw) * hDist,
      );
      camera.lookAt(rt.camFocus);

      renderer.render(scene, camera);

      // Project upright HTML markers cleanly onto exact 3D anchors with screen-space anti-overlap nudging
      const ov = overlayRef.current;
      if (ov) {
        const cw = dom.clientWidth;
        const ch = dom.clientHeight;
        const nodes = ov.querySelectorAll<HTMLElement>('[data-pin-kind]');
        const projected: {
          el: HTMLElement;
          kind: string;
          pinId: string;
          sx: number;
          sy: number;
          prio: number;
        }[] = [];

        nodes.forEach((el) => {
          const kind = el.dataset.pinKind || '';
          const pinId = el.dataset.pinId || '';
          const hasSelEnc = el.dataset.hasSelectedEnc === '1';
          const hasSelBook = el.dataset.hasSelectedBook === '1';
          const isMulti = el.dataset.clusterMulti === '1';
          const isBookOnly = el.dataset.clusterBookOnly === '1';
          if (rt.inOverlay) {
            const keep = kind === 'player' || (kind === 'cluster' && hasSelEnc);
            if (!keep) {
              el.style.display = 'none';
              return;
            }
          }
          let p3: THREE.Vector3 | undefined;
          if (kind === 'player') {
            p3 = playerLabelAnchor.set(rt.avatarCurr.x, rt.avatarCurr.y + 1.75 + strideBob, rt.avatarCurr.z);
          } else if (kind === 'cluster') {
            p3 = clusterAnchorsRef.current.get(pinId);
          } else if (kind === 'sub') {
            p3 = subAnchors.get(pinId);
          }
          if (!p3) {
            el.style.display = 'none';
            return;
          }
          projVec.copy(p3).project(camera);
          if (projVec.z > 1 || projVec.z < -1) {
            el.style.display = 'none';
            return;
          }
          const sx = (projVec.x * 0.5 + 0.5) * cw;
          const sy = (-projVec.y * 0.5 + 0.5) * ch;
          if (sx < -100 || sx > cw + 100 || sy < -80 || sy > ch + 80) {
            el.style.display = 'none';
          } else {
            const prio =
              hasSelEnc
                ? 50
                : kind === 'player'
                  ? 40
                  : hasSelBook
                    ? 36
                    : isMulti
                      ? 32
                      : kind === 'cluster' && !isBookOnly
                        ? 25
                        : kind === 'cluster'
                          ? 16
                          : 8;
            projected.push({ el, kind, pinId, sx, sy, prio });
          }
        });

        projected.sort((a, b) => b.prio - a.prio || b.sy - a.sy);
        const placedBoxes: { x: number; y: number; hw: number; hh: number }[] = [];

        for (const item of projected) {
          let adjY = item.sy;
          if (item.kind === 'cluster' || item.kind === 'player') {
            const isSingleBook =
              item.kind === 'cluster' &&
              item.el.dataset.clusterMulti !== '1' &&
              item.el.dataset.clusterBookOnly === '1';
            const hw = item.kind === 'player' ? 54 : isSingleBook ? 22 : 70;
            const hh = item.kind === 'player' ? 16 : isSingleBook ? 15 : 29;
            for (let pass = 0; pass < 3; pass++) {
              let hit = false;
              for (const b of placedBoxes) {
                if (Math.abs(item.sx - b.x) < hw + b.hw && Math.abs(adjY - b.y) < hh + b.hh) {
                  adjY = b.y - (hh + b.hh) - 3;
                  hit = true;
                }
              }
              if (!hit) break;
            }
            placedBoxes.push({ x: item.sx, y: adjY, hw, hh });
          }
          item.el.style.display = 'block';
          item.el.style.transform = `translate3d(${item.sx.toFixed(1)}px, ${adjY.toFixed(1)}px, 0) translate(-50%, -100%)`;
        }
      }
    };

    raf = requestAnimationFrame(tick);

    return () => {
      alive = false;
      cancelAnimationFrame(raf);
      ro.disconnect();
      dom.removeEventListener('mousedown', onMouseDown);
      window.removeEventListener('mousemove', onMouseMove);
      window.removeEventListener('mouseup', onMouseUp);
      dom.removeEventListener('wheel', onWheel);
      dom.removeEventListener('contextmenu', onContextMenu);
      disposables.forEach((d) => d.dispose());
      renderer.dispose();
    };
  }, [map, playerPreset.pawnColorHex, campNightMode, startCoord?.x, startCoord?.z, encounters, books, showBooks, collectedBookIds, terrainModel]);

  return (
    <div className="relative isolate z-0 h-full w-full overflow-hidden bg-[#100D17] select-none">
      <div ref={containerRef} className="h-full w-full cursor-grab active:cursor-grabbing" />

      {/* Upright Retina-Crisp Projected HTML Labels (strictly confined inside isolate z-0 so HUD/menus always float on top!) */}
      <div ref={overlayRef} className="pointer-events-none absolute inset-0 z-10 overflow-hidden">
        {/* Subregion Landmarks */}
        {map.subregions.map((sr) => (
          <div
            key={sr.id}
            data-pin-kind="sub"
            data-pin-id={sr.id}
            style={{ position: 'absolute', left: 0, top: 0, display: 'none', zIndex: 3 }}
          >
            <div className="rounded-md border border-[#D4AF6A]/35 bg-[#120E1A]/75 px-1.5 py-0.5 text-[10px] font-bold tracking-wide text-[#F0D08A]/90 shadow whitespace-nowrap">
              {sr.name_vi}
            </div>
          </div>
        ))}

        {/* Clustered & Single Map Pins (Nearby NPCs & Books automatically group into clickable ×2 / ×3 / ×4 badges!) */}
        {clusters.map((cluster) => {
          const isMulti = cluster.items.length >= 2;
          const isBookOnly = cluster.encItems.length === 0;
          const selEncInCluster = selectedEnc
            ? cluster.encItems.find((e) => e.encounter_id === selectedEnc.encounter_id) || null
            : null;
          const selBookInCluster = selectedBook
            ? cluster.bookItems.find((b) => b.book_id === selectedBook.book_id) || null
            : null;
          const hasSelected = Boolean(selEncInCluster || selBookInCluster);
          const hasStoryBang = cluster.encItems.some((e) => exclamationIds?.has(e.encounter_id));
          const isClusterOpen = activeOpenCluster?.clusterId === cluster.clusterId;

          // Single standalone Book pin
          if (!isMulti && cluster.items[0].kind === 'book') {
            const bk = cluster.items[0].book;
            const isSel = Boolean(selBookInCluster);
            const isCollected = collectedBookIds.has(bk.book_id);
            return (
              <div
                key={cluster.clusterId}
                data-pin-kind="cluster"
                data-pin-id={cluster.clusterId}
                data-has-selected-enc="0"
                data-has-selected-book={isSel ? '1' : '0'}
                data-cluster-multi="0"
                data-cluster-book-only="1"
                style={{
                  position: 'absolute',
                  left: 0,
                  top: 0,
                  display: 'none',
                  zIndex: isSel ? 29 : 14,
                }}
                className="pointer-events-auto hover:!z-40"
              >
                <button
                  type="button"
                  onMouseDown={(ev) => ev.stopPropagation()}
                  onClick={(ev) => {
                    ev.stopPropagation();
                    setOpenCluster(null);
                    cbRef.current.onSelectBook(bk, false);
                  }}
                  onDoubleClick={(ev) => {
                    ev.stopPropagation();
                    setOpenCluster(null);
                    cbRef.current.onSelectBook(bk, true);
                  }}
                  title={`${bk.title_vi100} — Nhấn để đi bộ tới nhặt & đọc sách (Nhấp đúp để đọc ngay)`}
                  className={`group flex items-center gap-1 rounded-full border px-1.5 py-1 text-[10px] font-bold shadow-lg transition whitespace-nowrap ${
                    isSel
                      ? 'border-amber-300 bg-amber-950/95 px-2.5 text-amber-100 ring-2 ring-amber-300/70 scale-110'
                      : isCollected
                        ? 'border-emerald-400/65 bg-[#10231D]/90 text-emerald-200 hover:px-2.5 hover:scale-105'
                        : 'border-amber-400/75 bg-[#22190E]/92 text-[#FDE68A] hover:border-amber-200 hover:px-2.5 hover:scale-105'
                  }`}
                >
                  {isCollected ? (
                    <Check className="h-3 w-3 shrink-0 text-emerald-300" />
                  ) : (
                    <BookOpen className="h-3 w-3 shrink-0 text-amber-300" />
                  )}
                  <span className={isSel ? 'max-w-[180px] truncate' : 'hidden group-hover:inline-block max-w-[165px] truncate'}>
                    {bk.title_vi100}
                  </span>
                </button>
              </div>
            );
          }

          // Single standalone NPC pin
          if (!isMulti && cluster.items[0].kind === 'enc') {
            const enc = cluster.items[0].enc;
            const isSel = Boolean(selEncInCluster);
            const shortTitle = enc.title_vi.includes(' — ') ? enc.title_vi.split(' — ')[0] : enc.title_vi;
            const borderCol =
              enc.encounter_type === 'monster'
                ? 'border-rose-400'
                : enc.encounter_type === 'ambush' || enc.encounter_type === 'trap'
                  ? 'border-amber-400'
                  : enc.encounter_type === 'secret_event'
                    ? 'border-purple-400'
                    : enc.encounter_type === 'waypoint'
                      ? 'border-teal-400'
                      : 'border-[#D4AF6A]';

            return (
              <div
                key={cluster.clusterId}
                data-pin-kind="cluster"
                data-pin-id={cluster.clusterId}
                data-has-selected-enc={isSel ? '1' : '0'}
                data-has-selected-book="0"
                data-cluster-multi="0"
                data-cluster-book-only="0"
                style={{
                  position: 'absolute',
                  left: 0,
                  top: 0,
                  display: 'none',
                  zIndex: isSel ? 30 : enc.is_curated ? 20 : 12,
                }}
                className="pointer-events-auto hover:!z-40"
              >
                <div
                  onMouseDown={(ev) => ev.stopPropagation()}
                  onClick={(ev) => {
                    ev.stopPropagation();
                    setOpenCluster(null);
                    cbRef.current.onSelectEncounter(enc, false);
                  }}
                  onDoubleClick={(ev) => {
                    ev.stopPropagation();
                    setOpenCluster(null);
                    cbRef.current.onSelectEncounter(enc, true);
                  }}
                  className="group flex flex-col items-center cursor-pointer"
                >
                  {isSel && enc.primary_dialog_uuid ? (
                    <button
                      type="button"
                      onMouseDown={(ev) => ev.stopPropagation()}
                      onClick={(ev) => {
                        ev.stopPropagation();
                        cbRef.current.onTalkEncounter(enc);
                      }}
                      className="mb-1 inline-flex items-center gap-1 rounded-full bg-[#D4AF6A] px-2.5 py-0.5 text-[10px] font-extrabold text-[#141018] shadow-lg hover:bg-[#FFE09E]"
                    >
                      <MessageSquare className="h-3 w-3" />{' '}
                      {enc.encounter_id === 'enc_camp_campfire' ? 'Nghỉ dài / Ngủ' : 'Trò chuyện'}
                    </button>
                  ) : hasStoryBang ? (
                    <div
                      className="mb-0.5 flex h-5 w-5 animate-bounce items-center justify-center rounded-full border-2 border-amber-100 bg-amber-400 text-xs font-black text-[#1A1004] shadow-[0_0_12px_rgba(251,191,36,0.95)]"
                      title="Nhân vật này có sự kiện hội thoại theo mạch đêm trại hiện tại (!)"
                    >
                      !
                    </div>
                  ) : null}

                  <div
                    className={`relative overflow-hidden rounded-full border-2 bg-[#181324] shadow-[0_4px_14px_rgba(0,0,0,0.75)] transition-transform ${borderCol} ${
                      enc.is_curated || isSel
                        ? 'h-10 w-10'
                        : 'h-7 w-7 opacity-90 group-hover:h-9 group-hover:w-9 group-hover:opacity-100'
                    } ${isSel ? 'ring-4 ring-[#F0D08A]/65 scale-110' : 'group-hover:scale-105'}`}
                  >
                    {enc.portrait_url ? (
                      <img src={enc.portrait_url} alt={enc.title_vi} draggable={false} className="h-full w-full object-cover" />
                    ) : enc.encounter_type === 'waypoint' ? (
                      <div className="flex h-full w-full items-center justify-center bg-teal-950/80 text-teal-300">
                        <Compass className="h-4.5 w-4.5" />
                      </div>
                    ) : (
                      <div className="flex h-full w-full items-center justify-center text-[#D4AF6A]">
                        <User className="h-4 w-4" />
                      </div>
                    )}
                  </div>

                  <div
                    className={`mt-1 rounded-md border px-2 py-0.5 text-center shadow-md whitespace-nowrap transition ${
                      isSel
                        ? 'border-[#D4AF6A] bg-[#1C162A]/95 text-[#FFF5E0]'
                        : enc.is_curated
                          ? 'border-[#382F4B] bg-[#130F1C]/90 text-[#EFE4CF]'
                          : 'hidden group-hover:block border-[#382F4B] bg-[#130F1C]/95 text-[#EFE4CF]'
                    }`}
                  >
                    <div className="flex items-center gap-1 text-[10.5px] font-semibold">
                      <span className={isSel ? 'max-w-[210px] truncate' : 'max-w-[135px] truncate group-hover:max-w-[210px]'}>
                        {isSel ? enc.title_vi : shortTitle}
                      </span>
                      <span
                        className={`rounded px-1 py-0.2 text-[9px] font-bold ${
                          enc.progress_pct >= 99 ? 'bg-emerald-950/80 text-emerald-300' : 'bg-amber-950/80 text-amber-300'
                        }`}
                      >
                        {enc.progress_pct}%
                      </span>
                    </div>
                  </div>

                  <div className="h-1.5 w-0.5 bg-[#D4AF6A]/70" />
                </div>
              </div>
            );
          }

          // Multi-Item Clustered Pin (×2, ×3, ×4...) — Clicking opens the clean N-item Picker Popover!
          const leadEnc = cluster.leadEnc;
          const secondEnc = cluster.encItems[1] || null;
          const shortLeadTitle = leadEnc
            ? leadEnc.title_vi.includes(' — ')
              ? leadEnc.title_vi.split(' — ')[0]
              : leadEnc.title_vi
            : `${cluster.bookItems.length} Sách / Tài liệu`;
          const allBooksCollected =
            isBookOnly && cluster.bookItems.every((bk) => collectedBookIds.has(bk.book_id));

          return (
            <div
              key={cluster.clusterId}
              data-pin-kind="cluster"
              data-pin-id={cluster.clusterId}
              data-has-selected-enc={selEncInCluster ? '1' : '0'}
              data-has-selected-book={selBookInCluster ? '1' : '0'}
              data-cluster-multi="1"
              data-cluster-book-only={isBookOnly ? '1' : '0'}
              style={{
                position: 'absolute',
                left: 0,
                top: 0,
                display: 'none',
                zIndex: isClusterOpen ? 35 : hasSelected ? 31 : 24,
              }}
              className="pointer-events-auto hover:!z-40"
            >
              <div className="group flex flex-col items-center">
                {selEncInCluster && selEncInCluster.primary_dialog_uuid ? (
                  <button
                    type="button"
                    onMouseDown={(ev) => ev.stopPropagation()}
                    onClick={(ev) => {
                      ev.stopPropagation();
                      setOpenCluster(null);
                      cbRef.current.onTalkEncounter(selEncInCluster);
                    }}
                    className="mb-1 inline-flex items-center gap-1 rounded-full bg-[#D4AF6A] px-2.5 py-0.5 text-[10px] font-extrabold text-[#141018] shadow-lg hover:bg-[#FFE09E]"
                  >
                    <MessageSquare className="h-3 w-3" />{' '}
                    {selEncInCluster.encounter_id === 'enc_camp_campfire' ? 'Nghỉ dài / Ngủ' : 'Trò chuyện'}
                  </button>
                ) : hasStoryBang ? (
                  <div
                    className="mb-0.5 flex h-5 w-5 animate-bounce items-center justify-center rounded-full border-2 border-amber-100 bg-amber-400 text-xs font-black text-[#1A1004] shadow-[0_0_12px_rgba(251,191,36,0.95)]"
                    title="Có đồng đội trong cụm này đang có sự kiện tối nay (!)"
                  >
                    !
                  </div>
                ) : null}

                <button
                  type="button"
                  onMouseDown={(ev) => ev.stopPropagation()}
                  onClick={(ev) => handleToggleClusterPopover(cluster.clusterId, ev)}
                  title={`Cụm ${cluster.items.length} mục gần nhau — Nhấn để mở danh sách chọn`}
                  className="flex flex-col items-center cursor-pointer focus:outline-none"
                >
                  <div className="relative">
                    <div
                      className={`relative flex h-11 w-11 items-center justify-center overflow-hidden rounded-full border-2 shadow-[0_4px_16px_rgba(0,0,0,0.85)] transition-transform ${
                        isClusterOpen || hasSelected
                          ? 'border-amber-200 bg-[#221A33] ring-4 ring-[#F0D08A]/70 scale-110'
                          : isBookOnly
                            ? allBooksCollected
                              ? 'border-emerald-300 bg-[#10251F] group-hover:scale-105'
                              : 'border-amber-300 bg-[#2A1D0E] group-hover:scale-105'
                            : 'border-amber-300 bg-[#1B152A] group-hover:scale-105'
                      }`}
                    >
                      {leadEnc ? (
                        leadEnc.portrait_url ? (
                          <img
                            src={leadEnc.portrait_url}
                            alt={leadEnc.title_vi}
                            draggable={false}
                            className="h-full w-full object-cover"
                          />
                        ) : leadEnc.encounter_type === 'waypoint' ? (
                          <Compass className="h-5 w-5 text-teal-300" />
                        ) : (
                          <User className="h-5 w-5 text-[#D4AF6A]" />
                        )
                      ) : allBooksCollected ? (
                        <Check className="h-5 w-5 text-emerald-300" />
                      ) : (
                        <BookOpen className="h-5 w-5 text-amber-300" />
                      )}
                    </div>

                    {/* Secondary mini indicator (Book badge if mixed NPC+Book, or 2nd NPC avatar if multi-NPC) */}
                    {leadEnc && cluster.bookItems.length > 0 ? (
                      <span
                        className="absolute -bottom-1 -left-1.5 flex h-5 w-5 items-center justify-center rounded-full border border-amber-200 bg-[#281B0D] text-amber-300 shadow"
                        title={`Gồm ${cluster.bookItems.length} cuốn sách gần đây`}
                      >
                        <BookOpen className="h-2.5 w-2.5" />
                      </span>
                    ) : secondEnc ? (
                      <span className="absolute -bottom-1 -left-1.5 flex h-5 w-5 items-center justify-center overflow-hidden rounded-full border border-[#D4AF6A] bg-[#1B152A] shadow">
                        {secondEnc.portrait_url ? (
                          <img src={secondEnc.portrait_url} alt={secondEnc.title_vi} draggable={false} className="h-full w-full object-cover" />
                        ) : (
                          <User className="h-2.5 w-2.5 text-[#D4AF6A]" />
                        )}
                      </span>
                    ) : null}

                    {/* Prominent ×2 / ×3 / ×4 Cluster Count Badge */}
                    <span className="absolute -right-2.5 -top-1.5 inline-flex min-w-[24px] items-center justify-center rounded-full border-2 border-[#FFF8E7] bg-gradient-to-b from-amber-300 to-amber-500 px-1.5 py-0.2 text-[10.5px] font-black leading-tight text-[#140E04] shadow-[0_2px_10px_rgba(0,0,0,0.9)]">
                      ×{cluster.items.length}
                    </span>
                  </div>

                  <div
                    className={`mt-1 rounded-md border px-2 py-0.5 text-center shadow-md whitespace-nowrap transition ${
                      isClusterOpen || hasSelected
                        ? 'border-amber-300 bg-[#201830]/96 text-[#FFF6E5]'
                        : 'border-[#4D3F63] bg-[#14101E]/92 text-[#F3E9D6] group-hover:border-amber-300'
                    }`}
                  >
                    <div className="flex items-center gap-1 text-[10.5px] font-bold">
                      <span className="max-w-[145px] truncate">{shortLeadTitle}</span>
                      {leadEnc && (
                        <span className="rounded bg-amber-400/20 px-1 py-0.2 text-[9px] font-extrabold text-amber-200">
                          +{cluster.items.length - 1} mục
                        </span>
                      )}
                    </div>
                  </div>

                  <div className="h-1.5 w-0.5 bg-amber-300/80" />
                </button>
              </div>
            </div>
          );
        })}

        {/* Player Badge floating cleanly over the 3D Adventurer Pawn */}
        <div
          data-pin-kind="player"
          style={{ position: 'absolute', left: 0, top: 0, display: 'none', zIndex: 25 }}
        >
          <div className="flex items-center gap-1 rounded-full border-2 border-emerald-200 bg-emerald-500 pl-1 pr-2 py-0.5 text-[10.5px] font-extrabold text-[#081510] shadow-[0_0_14px_rgba(52,211,153,0.8)] whitespace-nowrap">
            {playerPreset.portraitUrl ? (
              <img
                src={playerPreset.portraitUrl}
                alt={playerPreset.shortVi}
                className="h-4 w-4 rounded-full object-cover border border-[#081510]/40"
              />
            ) : (
              <span className="flex h-4 w-4 items-center justify-center rounded-full bg-[#081510]/20 text-[9px]">★</span>
            )}
            <span>
              {playerPreset.shortVi} ({getGenderSymbol(playerGender)})
            </span>
          </div>
        </div>
      </div>

      {/* Floating Cluster Picker Popover when user clicks a ×2 / ×3 / ×4 badge */}
      {activeOpenCluster && openCluster && (
        <MapPinClusterPopover
          cluster={activeOpenCluster}
          anchorX={openCluster.x}
          anchorY={openCluster.y}
          containerW={openCluster.w}
          containerH={openCluster.h}
          collectedBookIds={collectedBookIds}
          exclamationIds={exclamationIds}
          selectedEncId={selectedEnc?.encounter_id}
          selectedBookId={selectedBook?.book_id}
          onSelectEncounter={(enc, dbl) => cbRef.current.onSelectEncounter(enc, dbl)}
          onTalkEncounter={(enc) => cbRef.current.onTalkEncounter(enc)}
          onSelectBook={(bk, imm) => cbRef.current.onSelectBook(bk, imm)}
          onClose={() => setOpenCluster(null)}
        />
      )}
    </div>
  );
};
