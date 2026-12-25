import React, { useEffect, useRef, useState } from 'react';
import * as THREE from 'three';
import { Dices, RotateCcw, Sparkles, X } from 'lucide-react';
import type { DiceResult } from '../types/bg3';

export interface Dice3DRollContext {
  title: string;
  subtitle?: string;
  dc: number;
  bonus: number;
  mode: 'normal' | 'advantage' | 'disadvantage';
  autoRoll?: boolean;
  onComplete?: (result: DiceResult) => void;
  onClose: () => void;
  rollFn: (dc: number, bonus: number, mode: 'normal' | 'advantage' | 'disadvantage') => Promise<DiceResult>;
}

interface FaceBasis {
  quat: THREE.Quaternion;
}

function buildD20Mesh(): { mesh: THREE.Mesh; wire: THREE.LineSegments; faces: Record<number, FaceBasis>; dispose: () => void } {
  const rawGeo = new THREE.IcosahedronGeometry(1.48, 0);
  const geo = rawGeo.index ? rawGeo.toNonIndexed() : rawGeo;
  if (geo !== rawGeo) rawGeo.dispose();
  geo.computeVertexNormals();

  const pos = geo.attributes.position;
  const cols = 4;
  const rows = 5;
  const cell = 256;
  const W = cols * cell;
  const H = rows * cell;

  const canvas = document.createElement('canvas');
  canvas.width = W;
  canvas.height = H;
  const ctx = canvas.getContext('2d')!;

  // Rich dark amethyst-obsidian faceted background
  ctx.fillStyle = '#1b1329';
  ctx.fillRect(0, 0, W, H);

  const uvs = new Float32Array(20 * 3 * 2);
  const faces: Record<number, FaceBasis> = {};

  const v0 = new THREE.Vector3();
  const v1 = new THREE.Vector3();
  const v2 = new THREE.Vector3();
  const c = new THREE.Vector3();
  const e1 = new THREE.Vector3();
  const e2 = new THREE.Vector3();
  const n = new THREE.Vector3();
  const tmp = new THREE.Vector3();

  for (let f = 0; f < 20; f++) {
    const num = f + 1;
    const i0 = f * 3;
    v0.fromBufferAttribute(pos, i0);
    v1.fromBufferAttribute(pos, i0 + 1);
    v2.fromBufferAttribute(pos, i0 + 2);

    c.copy(v0).add(v1).add(v2).divideScalar(3);
    e1.subVectors(v1, v0).normalize();
    tmp.subVectors(v2, v0);
    n.crossVectors(e1, tmp).normalize();
    if (n.dot(c) < 0) n.negate();
    e2.crossVectors(n, e1).normalize();

    // Matrix R = [e1 | e2 | n]^T rotates face normal -> +Z (towards camera) and +e2 -> +Y (upright)
    const basisMat = new THREE.Matrix4().makeBasis(e1, e2, n).transpose();
    const quat = new THREE.Quaternion().setFromRotationMatrix(basisMat);
    faces[num] = { quat };

    const col = f % cols;
    const row = Math.floor(f / cols);
    const cx = (col + 0.5) * cell;
    const cy = (row + 0.5) * cell;

    // Project triangle vertices onto (e1, e2) plane to draw exact bevel border & UVs
    const pts2d: [number, number][] = [];
    let maxR = 0.001;
    const rels: [number, number][] = [];
    for (const vk of [v0, v1, v2]) {
      tmp.subVectors(vk, c);
      const dx = tmp.dot(e1);
      const dy = tmp.dot(e2);
      rels.push([dx, dy]);
      maxR = Math.max(maxR, Math.hypot(dx, dy));
    }
    const pxScale = (cell * 0.41) / maxR;
    for (let k = 0; k < 3; k++) {
      const px = cx + rels[k][0] * pxScale;
      const py = cy - rels[k][1] * pxScale;
      pts2d.push([px, py]);
      uvs[(i0 + k) * 2] = px / W;
      uvs[(i0 + k) * 2 + 1] = 1 - py / H;
    }

    // Facet gradient fill
    const grad = ctx.createRadialGradient(cx, cy, 8, cx, cy, cell * 0.46);
    if (num === 20) {
      grad.addColorStop(0, '#5a3f14');
      grad.addColorStop(1, '#271a0b');
    } else if (num === 1) {
      grad.addColorStop(0, '#4c141d');
      grad.addColorStop(1, '#1f0a10');
    } else {
      grad.addColorStop(0, '#2e2146');
      grad.addColorStop(1, '#150f22');
    }
    ctx.beginPath();
    ctx.moveTo(pts2d[0][0], pts2d[0][1]);
    ctx.lineTo(pts2d[1][0], pts2d[1][1]);
    ctx.lineTo(pts2d[2][0], pts2d[2][1]);
    ctx.closePath();
    ctx.fillStyle = grad;
    ctx.fill();

    // Engraved golden inner triangle border
    ctx.lineWidth = 4;
    ctx.strokeStyle = num === 20 ? '#FDE68A' : num === 1 ? '#FDA4AF' : 'rgba(212, 175, 106, 0.55)';
    ctx.stroke();

    // Crisp BG3 engraved numeral
    ctx.save();
    ctx.textAlign = 'center';
    ctx.textBaseline = 'middle';
    ctx.font = num >= 10 ? '900 58px Georgia, serif' : '900 66px Georgia, serif';
    ctx.shadowColor = 'rgba(0,0,0,0.85)';
    ctx.shadowBlur = 6;
    ctx.fillStyle = num === 20 ? '#FEF08A' : num === 1 ? '#FECDD3' : '#F6DC9F';
    ctx.fillText(String(num), cx, cy + 2);
    if (num === 6 || num === 9) {
      ctx.fillRect(cx - 14, cy + 30, 28, 3.5);
    }
    ctx.restore();
  }

  geo.setAttribute('uv', new THREE.BufferAttribute(uvs, 2));

  const tex = new THREE.CanvasTexture(canvas);
  tex.colorSpace = THREE.SRGBColorSpace;
  tex.anisotropy = 4;

  const mat = new THREE.MeshStandardMaterial({
    map: tex,
    roughness: 0.32,
    metalness: 0.45,
    flatShading: true,
  });

  const mesh = new THREE.Mesh(geo, mat);

  const edgeGeo = new THREE.EdgesGeometry(geo, 12);
  const edgeMat = new THREE.LineBasicMaterial({ color: 0xe6c37a, transparent: true, opacity: 0.85 });
  const wire = new THREE.LineSegments(edgeGeo, edgeMat);
  mesh.add(wire);

  return {
    mesh,
    wire,
    faces,
    dispose: () => {
      geo.dispose();
      tex.dispose();
      mat.dispose();
      edgeGeo.dispose();
      edgeMat.dispose();
    },
  };
}

export const Dice3DRoller: React.FC<{ ctx: Dice3DRollContext }> = ({ ctx }) => {
  const mountRef = useRef<HTMLDivElement | null>(null);
  const [rolling, setRolling] = useState(false);
  const [result, setResult] = useState<DiceResult | null>(null);
  const [bonus, setBonus] = useState(ctx.bonus);
  const [mode, setMode] = useState<'normal' | 'advantage' | 'disadvantage'>(ctx.mode);

  const animRef = useRef<{
    active: boolean;
    startTime: number;
    duration: number;
    targetQuat: THREE.Quaternion;
    spinAxis: THREE.Vector3;
    pendingResult: DiceResult | null;
  }>({
    active: false,
    startTime: 0,
    duration: 1180,
    targetQuat: new THREE.Quaternion(),
    spinAxis: new THREE.Vector3(1, 0.8, 0.4).normalize(),
    pendingResult: null,
  });
  const facesRef = useRef<Record<number, FaceBasis>>({});
  const pointLightRef = useRef<THREE.PointLight | null>(null);

  useEffect(() => {
    const el = mountRef.current;
    if (!el) return;

    const W = 300;
    const H = 250;
    const scene = new THREE.Scene();
    const camera = new THREE.PerspectiveCamera(36, W / H, 0.1, 50);
    camera.position.set(0, 0, 5.4);
    camera.lookAt(0, 0, 0);

    const renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true });
    renderer.setSize(W, H);
    renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
    renderer.outputColorSpace = THREE.SRGBColorSpace;
    el.innerHTML = '';
    el.appendChild(renderer.domElement);

    const amb = new THREE.AmbientLight(0xfff1d6, 1.35);
    scene.add(amb);
    const keyLight = new THREE.DirectionalLight(0xffe6b3, 2.2);
    keyLight.position.set(3, 4, 5);
    scene.add(keyLight);
    const rimLight = new THREE.PointLight(0xa855f7, 2.4, 15);
    rimLight.position.set(-3.5, -2.5, 3);
    scene.add(rimLight);
    pointLightRef.current = rimLight;

    // Subtle glowing magic rune ring behind D20
    const ringGeo = new THREE.RingGeometry(1.72, 1.84, 48);
    const ringMat = new THREE.MeshBasicMaterial({ color: 0xd4af6a, transparent: true, opacity: 0.35, side: THREE.DoubleSide });
    const ring = new THREE.Mesh(ringGeo, ringMat);
    ring.position.z = -0.6;
    scene.add(ring);

    const d20 = buildD20Mesh();
    facesRef.current = d20.faces;
    if (d20.faces[20]) {
      d20.mesh.quaternion.copy(d20.faces[20].quat);
    }
    scene.add(d20.mesh);

    let raf = 0;
    const spinQuat = new THREE.Quaternion();
    const tick = (now: number) => {
      raf = requestAnimationFrame(tick);
      ring.rotation.z += 0.006;

      const st = animRef.current;
      if (st.active) {
        const t = Math.min(1, (now - st.startTime) / st.duration);
        const ease = 1 - Math.pow(1 - t, 3.2);
        const remainingSpin = (1 - ease) * Math.PI * 6.5;
        spinQuat.setFromAxisAngle(st.spinAxis, remainingSpin);
        d20.mesh.quaternion.multiplyQuaternions(spinQuat, st.targetQuat);

        // Physical table bounce scale & height
        const bounce = Math.sin(t * Math.PI * 2.5) * (1 - ease) * 0.38;
        d20.mesh.position.y = bounce;
        const sc = 1 + Math.sin(t * Math.PI) * 0.12;
        d20.mesh.scale.setScalar(sc);

        if (t >= 1) {
          st.active = false;
          d20.mesh.quaternion.copy(st.targetQuat);
          d20.mesh.position.set(0, 0, 0);
          d20.mesh.scale.setScalar(1);
          if (st.pendingResult) {
            const r = st.pendingResult;
            st.pendingResult = null;
            setResult(r);
            setRolling(false);
            if (pointLightRef.current) {
              pointLightRef.current.color.setHex(r.natural === 20 ? 0xfacc15 : r.success ? 0x34d399 : 0xf43f5e);
              pointLightRef.current.intensity = r.natural === 20 || r.natural === 1 ? 4.2 : 2.8;
            }
          }
        }
      } else if (!result) {
        // Gentle idle float before first roll
        d20.mesh.position.y = Math.sin(now * 0.0025) * 0.06;
        d20.mesh.rotation.z = Math.sin(now * 0.0014) * 0.04;
      }

      renderer.render(scene, camera);
    };
    raf = requestAnimationFrame(tick);

    return () => {
      cancelAnimationFrame(raf);
      ringGeo.dispose();
      ringMat.dispose();
      d20.dispose();
      renderer.dispose();
    };
  }, []);

  const triggerRoll = async () => {
    if (rolling) return;
    setRolling(true);
    setResult(null);
    try {
      const res = await ctx.rollFn(ctx.dc, bonus, mode);
      const face = facesRef.current[res.natural] || facesRef.current[20];
      animRef.current = {
        active: true,
        startTime: performance.now(),
        duration: 1150,
        targetQuat: face ? face.quat.clone() : new THREE.Quaternion(),
        spinAxis: new THREE.Vector3(Math.random() * 2 - 1 || 0.7, 0.9, Math.random() * 1.4 - 0.7).normalize(),
        pendingResult: res,
      };
    } catch {
      setRolling(false);
    }
  };

  useEffect(() => {
    if (ctx.autoRoll) {
      triggerRoll();
    }
  }, []);

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/75 backdrop-blur-sm p-4">
      <div className="relative w-full max-w-md overflow-hidden rounded-2xl border-2 border-[#D4AF6A]/75 bg-gradient-to-b from-[#1A1426] via-[#120E1A] to-[#0D0A13] p-5 shadow-[0_0_60px_rgba(212,175,106,0.28)]">
        <button
          onClick={ctx.onClose}
          className="absolute right-3.5 top-3.5 rounded-lg p-1 text-[#A89E8B] hover:bg-[#261F33] hover:text-[#FFF3DC]"
          title="Đóng (Esc)"
        >
          <X className="h-4 w-4" />
        </button>

        <div className="text-center">
          <div className="inline-flex items-center gap-1.5 rounded-full border border-[#D4AF6A]/45 bg-[#261E34] px-3 py-0.5 text-[11px] font-semibold uppercase tracking-wider text-[#F0D08A]">
            <Dices className="h-3.5 w-3.5" /> Kiểm Tra Xúc Xắc D20 • DC {ctx.dc}
          </div>
          <h3 className="mt-2 font-display text-base font-bold text-[#FFF5E1]">{ctx.title}</h3>
          {ctx.subtitle && <p className="mt-0.5 text-xs text-[#B5A995] line-clamp-2">{ctx.subtitle}</p>}
        </div>

        {/* 3D WebGL Icosahedron Canvas */}
        <div
          onClick={() => !rolling && !result && triggerRoll()}
          className="my-2 flex flex-col items-center justify-center cursor-pointer select-none"
          title="Nhấn vào xúc xắc để tung D20"
        >
          <div ref={mountRef} className="h-[250px] w-[300px] flex items-center justify-center" />
          {!rolling && !result && (
            <span className="text-[11px] font-medium text-[#D4AF6A] animate-pulse">
              Nhấn vào viên xúc xắc 3D hoặc nút bên dưới để đổ!
            </span>
          )}
          {rolling && <span className="text-xs font-semibold text-purple-200">Đang lăn xúc xắc 20 mặt...</span>}
        </div>

        {/* Bonus & Advantage Controls */}
        <div className="grid grid-cols-2 gap-2.5 rounded-xl border border-[#2F273E] bg-[#14101D] p-2.5 text-xs">
          <div>
            <label className="text-[10px] text-[#A89E8B]">
              Hệ số kỹ năng: <strong className="text-[#F0D08A]">{bonus >= 0 ? `+${bonus}` : bonus}</strong>
            </label>
            <input
              type="range"
              min={-2}
              max={14}
              value={bonus}
              disabled={rolling}
              onChange={(e) => setBonus(Number(e.target.value))}
              className="w-full accent-[#D4AF6A]"
            />
          </div>
          <div>
            <label className="text-[10px] text-[#A89E8B]">Chế độ đổ</label>
            <select
              value={mode}
              disabled={rolling}
              onChange={(e) => setMode(e.target.value as 'normal' | 'advantage' | 'disadvantage')}
              className="mt-0.5 w-full rounded border border-[#3B3348] bg-[#0C0A10] px-2 py-1 text-[11px] text-[#F3EAD8]"
            >
              <option value="normal">Bình thường (1d20)</option>
              <option value="advantage">Lợi thế (2d20 lấy cao)</option>
              <option value="disadvantage">Bất lợi (2d20 lấy thấp)</option>
            </select>
          </div>
        </div>

        {/* Result Banner */}
        {result && (
          <div
            className={`mt-3 rounded-xl border px-3.5 py-2.5 text-center ${
              result.natural === 20
                ? 'border-amber-400 bg-amber-950/70 text-amber-100'
                : result.success
                  ? 'border-emerald-400/70 bg-emerald-950/70 text-emerald-100'
                  : 'border-rose-400/70 bg-rose-950/70 text-rose-100'
            }`}
          >
            <div className="text-sm font-extrabold tracking-wide uppercase">
              {result.natural === 20 ? '✨ THÀNH CÔNG CHÍ MẠNG (NAT 20)!' : result.natural === 1 ? '💀 THẤT BẠI CHÍ MẠNG (NAT 1)!' : result.label}
            </div>
            <div className="mt-0.5 text-xs opacity-90">
              Xúc xắc gốc: <strong>[{result.rolls.join(', ')}]</strong> {bonus >= 0 ? `+ ${bonus}` : `- ${Math.abs(bonus)}`} ={' '}
              <strong className="text-sm">{result.total}</strong> (Yêu cầu DC <strong>{ctx.dc}</strong>)
            </div>
          </div>
        )}

        {/* Action Buttons */}
        <div className="mt-3.5 flex items-center justify-center gap-2">
          {!result ? (
            <button
              onClick={triggerRoll}
              disabled={rolling}
              className="inline-flex w-full items-center justify-center gap-2 rounded-xl bg-[#D4AF6A] px-4 py-2.5 text-xs font-extrabold uppercase tracking-wider text-[#141018] hover:bg-[#E7C683] disabled:opacity-50"
            >
              <Dices className="h-4 w-4" /> {rolling ? 'Đang đổ D20...' : `Tung Xúc Xắc D20 (DC ${ctx.dc})`}
            </button>
          ) : (
            <>
              <button
                onClick={triggerRoll}
                className="inline-flex items-center justify-center gap-1.5 rounded-xl border border-[#493E5C] bg-[#211B2E] px-3.5 py-2 text-xs font-semibold text-[#E5DAC5] hover:border-[#D4AF6A]"
              >
                <RotateCcw className="h-3.5 w-3.5" /> Đổ lại (Cảm hứng)
              </button>
              <button
                onClick={() => {
                  if (ctx.onComplete) ctx.onComplete(result);
                  else ctx.onClose();
                }}
                className="inline-flex flex-1 items-center justify-center gap-1.5 rounded-xl bg-[#D4AF6A] px-4 py-2 text-xs font-extrabold text-[#141018] hover:bg-[#E7C683]"
              >
                <Sparkles className="h-3.5 w-3.5" /> Tiếp tục theo kết quả →
              </button>
            </>
          )}
        </div>
      </div>
    </div>
  );
};
