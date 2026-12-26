import React, { useEffect, useRef, useState } from 'react';
import * as THREE from 'three';
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';
import { RoomEnvironment } from 'three/addons/environments/RoomEnvironment.js';
import type {
  CameraPreset,
  TwinEvaluationSample,
  TwinTelemetryConfig,
  TwinViewMode,
} from '../types/contracts';
import {
  TWIN_GRID_SIZE,
  buildTrajectories,
  evaluateSurfaceHeight,
  formatSci,
  type TwinParams,
} from '../math/twins';

interface AlgorithmicTwin3DProps {
  config: TwinTelemetryConfig;
  params: TwinParams;
  step: number;
  sample: TwinEvaluationSample;
  viewMode: TwinViewMode;
  onViewModeChange: (mode: TwinViewMode) => void;
  showOracle: boolean;
  onToggleOracle: (v: boolean) => void;
  showV2: boolean;
  onToggleV2: (v: boolean) => void;
  showV1: boolean;
  onToggleV1: (v: boolean) => void;
  showBaseline: boolean;
  onToggleBaseline: (v: boolean) => void;
  onSelectV1Fault: () => void;
  onSelectV2Curve: () => void;
}

const _projVec = new THREE.Vector3();
const _targetPos = new THREE.Vector3();
const _targetLook = new THREE.Vector3();

function worldX(u: number): number {
  return (u - 0.5) * 4.4;
}
function worldZ(v: number): number {
  return (v - 0.5) * 4.4;
}
function worldY(val: number): number {
  return Math.max(0, Math.min(3.55, val)) * 0.92 - 1.1;
}

function detectSoftwareGl(): boolean {
  try {
    const probe = document.createElement('canvas');
    const gl = probe.getContext('webgl2') || probe.getContext('webgl');
    if (!gl) return true;
    const ext = gl.getExtension('WEBGL_debug_renderer_info');
    const param = ext ? ext.UNMASKED_RENDERER_WEBGL : gl.RENDERER;
    const gpu = String(gl.getParameter(param) || '');
    gl.getExtension('WEBGL_lose_context')?.loseContext();
    return /SwiftShader|llvmpipe|softpipe|Software|Basic Render/i.test(gpu);
  } catch {
    return true;
  }
}

export const AlgorithmicTwin3D: React.FC<AlgorithmicTwin3DProps> = ({
  config,
  params,
  step,
  sample,
  viewMode,
  onViewModeChange,
  showOracle,
  onToggleOracle,
  showV2,
  onToggleV2,
  showV1,
  onToggleV1,
  showBaseline,
  onToggleBaseline,
  onSelectV1Fault,
  onSelectV2Curve,
}) => {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const canvasMountRef = useRef<HTMLDivElement | null>(null);
  const [cameraPreset, setCameraPreset] = useState<CameraPreset>('orbit');

  // Projected label DOM refs so camera updates never trigger 60Hz React state updates
  const oracleLabelRef = useRef<HTMLDivElement | null>(null);
  const faultLabelRef = useRef<HTMLDivElement | null>(null);
  const v2LabelRef = useRef<HTMLDivElement | null>(null);
  const tooltipCardRef = useRef<HTMLDivElement | null>(null);
  const axisXLabelRef = useRef<HTMLDivElement | null>(null);
  const axisYLabelRef = useRef<HTMLDivElement | null>(null);
  const axisZLabelRef = useRef<HTMLDivElement | null>(null);

  // Latest props stored in refs for stable WebGL lifecycle
  const propsRef = useRef({
    config,
    params,
    step,
    sample,
    viewMode,
    showOracle,
    showV2,
    showV1,
    showBaseline,
    onSelectV1Fault,
    onSelectV2Curve,
  });
  propsRef.current = {
    config,
    params,
    step,
    sample,
    viewMode,
    showOracle,
    showV2,
    showV1,
    showBaseline,
    onSelectV1Fault,
    onSelectV2Curve,
  };

  // Imperative handles exposed from mount effect
  const sceneApiRef = useRef<{
    rebuildData: () => void;
    applyCameraPreset: (preset: CameraPreset) => void;
    requestRender: () => void;
  } | null>(null);

  useEffect(() => {
    const mount = canvasMountRef.current;
    if (!mount) return;

    const isSoftwareGl = detectSoftwareGl();
    const width = Math.max(320, mount.clientWidth || 640);
    const height = Math.max(280, mount.clientHeight || 400);

    const scene = new THREE.Scene();
    scene.background = new THREE.Color('#151719');

    const camera = new THREE.PerspectiveCamera(34, width / height, 0.1, 80);
    camera.position.set(5.25, 3.35, 6.65);

    const renderer = new THREE.WebGLRenderer({
      antialias: !isSoftwareGl,
      powerPreference: 'high-performance',
    });
    renderer.outputColorSpace = THREE.SRGBColorSpace;
    renderer.toneMapping = THREE.ACESFilmicToneMapping;
    renderer.toneMappingExposure = 1.1;
    renderer.setPixelRatio(isSoftwareGl ? 1 : Math.min(window.devicePixelRatio || 1, 2));
    renderer.setSize(width, height);
    renderer.shadowMap.enabled = false;

    mount.appendChild(renderer.domElement);
    renderer.domElement.style.display = 'block';
    renderer.domElement.style.width = '100%';
    renderer.domElement.style.height = '100%';
    renderer.domElement.setAttribute('data-testid', 'twin-webgl-canvas');

    const pmrem = new THREE.PMREMGenerator(renderer);
    scene.environment = pmrem.fromScene(new RoomEnvironment(), 0.04).texture;
    pmrem.dispose();

    // Studio warm/cool contrast lighting
    const hemi = new THREE.HemisphereLight(0xdce6f5, 0x262118, 0.85);
    scene.add(hemi);
    const keyLight = new THREE.DirectionalLight(0xfff1d6, 1.35);
    keyLight.position.set(5, 8, 6);
    scene.add(keyLight);
    const rimLight = new THREE.DirectionalLight(0x7ca2c8, 0.45);
    rimLight.position.set(-5, 4, -5);
    scene.add(rimLight);

    const controls = new OrbitControls(camera, renderer.domElement);
    controls.enableDamping = !isSoftwareGl;
    controls.dampingFactor = 0.08;
    controls.minDistance = 3.2;
    controls.maxDistance = 13.0;
    controls.maxPolarAngle = Math.PI * 0.49;
    controls.target.set(0.0, 0.05, 0.0);
    controls.update();

    // Static precision coordinate box & graphite gridlines
    const gridGroup = new THREE.Group();
    scene.add(gridGroup);

    const baseFloorY = -1.1;
    const gridSize = 4.4;
    const floorGrid = new THREE.GridHelper(gridSize, 10, 0x3b4046, 0x262a2e);
    floorGrid.position.set(0, baseFloorY, 0);
    gridGroup.add(floorGrid);

    // Back walls gridlines (Z = -2.2 and X = -2.2)
    const wallLineMat = new THREE.LineBasicMaterial({ color: 0x2c3136, transparent: true, opacity: 0.72 });
    const framePts: number[] = [];
    const maxY = 1.95;
    for (let i = 0; i <= 6; i++) {
      const yy = baseFloorY + (i / 6) * (maxY - baseFloorY);
      // back Z wall
      framePts.push(-2.2, yy, -2.2, 2.2, yy, -2.2);
      // back X wall
      framePts.push(-2.2, yy, -2.2, -2.2, yy, 2.2);
    }
    for (let i = 0; i <= 5; i++) {
      const p = -2.2 + (i / 5) * 4.4;
      framePts.push(p, baseFloorY, -2.2, p, maxY, -2.2);
      framePts.push(-2.2, baseFloorY, p, -2.2, maxY, p);
    }
    const wallGeo = new THREE.BufferGeometry();
    wallGeo.setAttribute('position', new THREE.Float32BufferAttribute(framePts, 3));
    gridGroup.add(new THREE.LineSegments(wallGeo, wallLineMat));

    // Crisp outer axis edges
    const axisMat = new THREE.LineBasicMaterial({ color: 0x78716c });
    const axisPts = [
      -2.2, baseFloorY, 2.2, 2.2, baseFloorY, 2.2, // X edge (front)
      2.2, baseFloorY, -2.2, 2.2, baseFloorY, 2.2, // Y/Z edge (right)
      2.2, baseFloorY, -2.2, 2.2, maxY, -2.2, // Z height edge (right-back)
      -2.2, baseFloorY, 2.2, -2.2, maxY, 2.2, // left height edge
    ];
    const axisGeo = new THREE.BufferGeometry();
    axisGeo.setAttribute('position', new THREE.Float32BufferAttribute(axisPts, 3));
    gridGroup.add(new THREE.LineSegments(axisGeo, axisMat));

    // Dynamic groups
    const surfaceGroup = new THREE.Group();
    const v2Group = new THREE.Group();
    const v1Group = new THREE.Group();
    const baselineGroup = new THREE.Group();
    const phaseStemGroup = new THREE.Group();
    scene.add(surfaceGroup, v2Group, v1Group, baselineGroup, phaseStemGroup);

    // Interactive anchor positions for 2D overlay labels
    const anchors = {
      oracle: new THREE.Vector3(1.15, 0.9, -1.05),
      fault: new THREE.Vector3(-1.5, 1.3, 0.0),
      v2Marker: new THREE.Vector3(0, 0, 0),
      v2Text: new THREE.Vector3(-1.2, 0.1, 0.5),
      axisX: new THREE.Vector3(0.0, baseFloorY - 0.35, 2.65),
      axisY: new THREE.Vector3(2.68, baseFloorY - 0.32, 0.0),
      axisZ: new THREE.Vector3(2.58, 0.48, -2.2),
    };

    const clickables: THREE.Object3D[] = [];

    function disposeGroup(group: THREE.Group) {
      while (group.children.length > 0) {
        const child = group.children[0];
        group.remove(child);
        if ((child as THREE.Mesh).geometry) {
          (child as THREE.Mesh).geometry.dispose();
        }
        const mat = (child as THREE.Mesh).material;
        if (Array.isArray(mat)) mat.forEach((m) => m.dispose());
        else if (mat) mat.dispose();
      }
    }

    function rebuildData() {
      const state = propsRef.current;
      const { twinType } = state.config;
      const { params: curParams, step: curStep, viewMode: curView } = state;

      disposeGroup(surfaceGroup);
      disposeGroup(v2Group);
      disposeGroup(v1Group);
      disposeGroup(baselineGroup);
      disposeGroup(phaseStemGroup);
      clickables.length = 0;

      // 1. Theoretical Oracle Surface (Burnished Amber Gold)
      const segs = TWIN_GRID_SIZE;
      const positions: number[] = [];
      const colors: number[] = [];
      const indices: number[] = [];
      const gridLineVerts: number[] = [];
      const lowColor = new THREE.Color('#473923');
      const midColor = new THREE.Color('#B47B1E');
      const highColor = new THREE.Color('#EAB949');
      const tmpC = new THREE.Color();

      const hGrid: number[][] = [];
      for (let iz = 0; iz <= segs; iz++) {
        const row: number[] = [];
        const v = iz / segs;
        for (let ix = 0; ix <= segs; ix++) {
          const u = ix / segs;
          const h = evaluateSurfaceHeight(twinType, u, v, curParams);
          row.push(h);
          const wx = worldX(u);
          const wz = worldZ(v);
          const wy = curView === 'phase' ? baseFloorY + 0.04 + h * 0.16 : worldY(h);
          positions.push(wx, wy, wz);
          const t = Math.max(0, Math.min(1, h / 2.6));
          if (t < 0.5) tmpC.lerpColors(lowColor, midColor, t * 2);
          else tmpC.lerpColors(midColor, highColor, (t - 0.5) * 2);
          colors.push(tmpC.r, tmpC.g, tmpC.b);
        }
        hGrid.push(row);
      }

      for (let iz = 0; iz < segs; iz++) {
        for (let ix = 0; ix < segs; ix++) {
          const a = iz * (segs + 1) + ix;
          const b = a + 1;
          const c = a + (segs + 1);
          const d = c + 1;
          indices.push(a, c, b, b, c, d);
        }
      }

      // Crisp parametric grid / contour lines over surface
      const lineStep = curView === 'isoline' ? 2 : 4;
      for (let iz = 0; iz <= segs; iz += lineStep) {
        const v = iz / segs;
        for (let ix = 0; ix < segs; ix++) {
          const u0 = ix / segs;
          const u1 = (ix + 1) / segs;
          const y0 = curView === 'phase' ? baseFloorY + 0.05 + hGrid[iz][ix] * 0.16 : worldY(hGrid[iz][ix]) + 0.012;
          const y1 = curView === 'phase' ? baseFloorY + 0.05 + hGrid[iz][ix + 1] * 0.16 : worldY(hGrid[iz][ix + 1]) + 0.012;
          gridLineVerts.push(worldX(u0), y0, worldZ(v), worldX(u1), y1, worldZ(v));
        }
      }
      for (let ix = 0; ix <= segs; ix += lineStep) {
        const u = ix / segs;
        for (let iz = 0; iz < segs; iz++) {
          const v0 = iz / segs;
          const v1 = (iz + 1) / segs;
          const y0 = curView === 'phase' ? baseFloorY + 0.05 + hGrid[iz][ix] * 0.16 : worldY(hGrid[iz][ix]) + 0.012;
          const y1 = curView === 'phase' ? baseFloorY + 0.05 + hGrid[iz + 1][ix] * 0.16 : worldY(hGrid[iz + 1][ix]) + 0.012;
          gridLineVerts.push(worldX(u), y0, worldZ(v0), worldX(u), y1, worldZ(v1));
        }
      }

      const surfGeo = new THREE.BufferGeometry();
      surfGeo.setAttribute('position', new THREE.Float32BufferAttribute(positions, 3));
      surfGeo.setAttribute('color', new THREE.Float32BufferAttribute(colors, 3));
      surfGeo.setIndex(indices);
      surfGeo.computeVertexNormals();

      if (curView !== 'isoline') {
        const surfMat = new THREE.MeshStandardMaterial({
          vertexColors: true,
          side: THREE.DoubleSide,
          transparent: true,
          opacity: curView === 'phase' ? 0.28 : 0.62,
          roughness: 0.48,
          metalness: 0.15,
          depthWrite: false,
        });
        const surfMesh = new THREE.Mesh(surfGeo, surfMat);
        surfaceGroup.add(surfMesh);
      } else {
        surfGeo.dispose();
      }

      const wireGeo = new THREE.BufferGeometry();
      wireGeo.setAttribute('position', new THREE.Float32BufferAttribute(gridLineVerts, 3));
      const wireMat = new THREE.LineBasicMaterial({
        color: 0xe6ad36,
        transparent: true,
        opacity: curView === 'isoline' ? 0.85 : 0.55,
      });
      surfaceGroup.add(new THREE.LineSegments(wireGeo, wireMat));
      surfaceGroup.visible = state.showOracle;

      // Update oracle label anchor near top crest of the surface
      const crestH = evaluateSurfaceHeight(twinType, 0.22, 0.24, curParams);
      anchors.oracle.set(worldX(0.68), worldY(Math.max(1.5, crestH * 0.82)) + 0.52, worldZ(0.22));

      // 2. Build Trajectories
      const traj = buildTrajectories(twinType, curParams);
      const safeStep = Math.max(0, Math.min(traj.length - 1, Math.round(curStep)));

      const v2Vecs = traj.map((p) => new THREE.Vector3(worldX(p.u), worldY(p.yV2) + 0.04, worldZ(p.v)));
      const v1Vecs = traj.map((p) => new THREE.Vector3(worldX(p.u), worldY(p.yV1) + 0.05, worldZ(p.v)));
      const baseVecs = traj.map((p) => new THREE.Vector3(worldX(p.u), worldY(p.yBaseline) + 0.05, worldZ(p.v)));

      // Emerald Example Twin (Repaired v2)
      const v2Curve = new THREE.CatmullRomCurve3(v2Vecs);
      const v2TubeGeo = new THREE.TubeGeometry(v2Curve, 80, 0.032, 8, false);
      const v2TubeMat = new THREE.MeshStandardMaterial({
        color: 0x22c55e,
        emissive: 0x15803d,
        emissiveIntensity: 0.75,
        roughness: 0.3,
        metalness: 0.1,
      });
      const v2Tube = new THREE.Mesh(v2TubeGeo, v2TubeMat);
      v2Tube.userData.role = 'v2';
      v2Group.add(v2Tube);
      clickables.push(v2Tube);

      // Glowing active marker sphere at step t
      const activePos = v2Vecs[safeStep];
      const markerGeo = new THREE.SphereGeometry(0.088, 16, 16);
      const markerMat = new THREE.MeshStandardMaterial({
        color: 0x4ade80,
        emissive: 0x22c55e,
        emissiveIntensity: 1.4,
        roughness: 0.2,
      });
      const marker = new THREE.Mesh(markerGeo, markerMat);
      marker.position.copy(activePos);
      marker.userData.role = 'v2';
      v2Group.add(marker);
      clickables.push(marker);

      // Subtle translucent halo ring around active marker
      const haloGeo = new THREE.RingGeometry(0.11, 0.16, 24);
      const haloMat = new THREE.MeshBasicMaterial({
        color: 0x22c55e,
        transparent: true,
        opacity: 0.55,
        side: THREE.DoubleSide,
      });
      const halo = new THREE.Mesh(haloGeo, haloMat);
      halo.position.copy(activePos);
      halo.rotation.x = -Math.PI / 2;
      v2Group.add(halo);

      // Vertical drop stem to floor grid for exact spatial reading
      const dropGeo = new THREE.BufferGeometry().setFromPoints([
        activePos,
        new THREE.Vector3(activePos.x, baseFloorY, activePos.z),
      ]);
      const dropMat = new THREE.LineDashedMaterial({ color: 0x22c55e, dashSize: 0.08, gapSize: 0.06, opacity: 0.6, transparent: true });
      const dropLine = new THREE.Line(dropGeo, dropMat);
      dropLine.computeLineDistances();
      v2Group.add(dropLine);

      v2Group.visible = state.showV2;
      anchors.v2Marker.copy(activePos);
      anchors.v2Text.copy(v2Vecs[Math.min(traj.length - 1, Math.max(8, Math.floor(safeStep * 0.55)))]);

      // Crimson v1 Buggy Ghost (dashed trajectory + NaN fracture marker)
      const v1LineGeo = new THREE.BufferGeometry().setFromPoints(v1Vecs);
      const v1LineMat = new THREE.LineDashedMaterial({
        color: 0xef4444,
        dashSize: 0.13,
        gapSize: 0.08,
        linewidth: 2,
      });
      const v1Line = new THREE.Line(v1LineGeo, v1LineMat);
      v1Line.computeLineDistances();
      v1Line.userData.role = 'v1';
      v1Group.add(v1Line);
      clickables.push(v1Line);

      const faultIdx = Math.max(0, Math.min(traj.length - 1, state.config.faultStepIndex));
      const faultPos = v1Vecs[faultIdx];
      const faultSphereGeo = new THREE.SphereGeometry(0.095, 16, 16);
      const faultSphereMat = new THREE.MeshStandardMaterial({
        color: 0xf87171,
        emissive: 0xc23b22,
        emissiveIntensity: 1.45,
        roughness: 0.25,
      });
      const faultNode = new THREE.Mesh(faultSphereGeo, faultSphereMat);
      faultNode.position.copy(faultPos);
      faultNode.userData.role = 'v1';
      v1Group.add(faultNode);
      clickables.push(faultNode);

      // Vertical spike line down from NaN fracture point
      const spikeGeo = new THREE.BufferGeometry().setFromPoints([
        faultPos,
        new THREE.Vector3(faultPos.x, baseFloorY, faultPos.z),
      ]);
      const spikeMat = new THREE.LineDashedMaterial({ color: 0xef4444, dashSize: 0.09, gapSize: 0.06, opacity: 0.5, transparent: true });
      const spike = new THREE.Line(spikeGeo, spikeMat);
      spike.computeLineDistances();
      v1Group.add(spike);

      // Cross-marker hit target around fault node for easy click picking
      const hitGeo = new THREE.SphereGeometry(0.28, 8, 8);
      const hitMat = new THREE.MeshBasicMaterial({ visible: false });
      const hitProxy = new THREE.Mesh(hitGeo, hitMat);
      hitProxy.position.copy(faultPos);
      hitProxy.userData.role = 'v1';
      v1Group.add(hitProxy);
      clickables.push(hitProxy);

      v1Group.visible = state.showV1;
      anchors.fault.copy(faultPos);

      // Optional Single-Prompt Baseline Ghost (amber-rose dashed)
      const baseGeo = new THREE.BufferGeometry().setFromPoints(baseVecs);
      const baseMat = new THREE.LineDashedMaterial({
        color: 0xf59e0b,
        dashSize: 0.09,
        gapSize: 0.09,
        transparent: true,
        opacity: 0.85,
      });
      const baseLine = new THREE.Line(baseGeo, baseMat);
      baseLine.computeLineDistances();
      baselineGroup.add(baseLine);
      baselineGroup.visible = state.showBaseline;

      // Phase-space gradient vector stems
      if (curView === 'phase') {
        const stemPts: number[] = [];
        for (let i = 0; i < traj.length; i += 6) {
          const p = v2Vecs[i];
          stemPts.push(p.x, baseFloorY, p.z, p.x, p.y, p.z);
        }
        const stemGeo = new THREE.BufferGeometry();
        stemGeo.setAttribute('position', new THREE.Float32BufferAttribute(stemPts, 3));
        const stemMat = new THREE.LineBasicMaterial({ color: 0x22c55e, transparent: true, opacity: 0.45 });
        phaseStemGroup.add(new THREE.LineSegments(stemGeo, stemMat));
      }
    }

    function updateProjectedOverlays() {
      const cw = renderer.domElement.clientWidth || 640;
      const ch = renderer.domElement.clientHeight || 400;
      const state = propsRef.current;

      const projectToEl = (
        worldPos: THREE.Vector3,
        el: HTMLDivElement | null,
        offsetX = 0,
        offsetY = 0,
        minX = 12,
        maxRight = 110,
        minY = 12,
        maxBottom = 26,
      ) => {
        if (!el) return;
        _projVec.copy(worldPos).project(camera);
        if (_projVec.z < -1 || _projVec.z > 1) {
          el.style.opacity = '0';
          return;
        }
        const sx = Math.max(minX, Math.min(cw - maxRight, (_projVec.x * 0.5 + 0.5) * cw + offsetX));
        const sy = Math.max(minY, Math.min(ch - maxBottom, (-_projVec.y * 0.5 + 0.5) * ch + offsetY));
        el.style.transform = `translate3d(${sx.toFixed(1)}px, ${sy.toFixed(1)}px, 0)`;
        el.style.opacity = '1';
      };

      if (oracleLabelRef.current) {
        oracleLabelRef.current.style.display = state.showOracle ? 'block' : 'none';
        projectToEl(anchors.oracle, oracleLabelRef.current, -18, -28, 220, 145, 22, 100);
      }
      if (faultLabelRef.current) {
        faultLabelRef.current.style.display = state.showV1 ? 'block' : 'none';
        // Keep fault callout clear below the top-left layer toggle overlay
        projectToEl(anchors.fault, faultLabelRef.current, 14, -8, 12, 165, 114, 120);
      }
      if (v2LabelRef.current) {
        v2LabelRef.current.style.display = state.showV2 ? 'block' : 'none';
        projectToEl(anchors.v2Text, v2LabelRef.current, -134, 14, 14, 175, 118, 60);
      }
      if (tooltipCardRef.current) {
        tooltipCardRef.current.style.display = state.showV2 ? 'block' : 'none';
        _projVec.copy(anchors.v2Marker).project(camera);
        const rawX = (_projVec.x * 0.5 + 0.5) * cw + 18;
        const rawY = (-_projVec.y * 0.5 + 0.5) * ch + 14;
        const tw = tooltipCardRef.current.offsetWidth || 328;
        const tx = Math.max(12, Math.min(cw - tw - 12, rawX));
        const ty = Math.max(114, Math.min(ch - 78, rawY));
        tooltipCardRef.current.style.transform = `translate3d(${tx.toFixed(1)}px, ${ty.toFixed(1)}px, 0)`;
        tooltipCardRef.current.style.opacity = '1';
      }
      projectToEl(anchors.axisX, axisXLabelRef.current, -60, 0, 16, 130, 20, 20);
      projectToEl(anchors.axisY, axisYLabelRef.current, -58, -2, 16, 160, 20, 20);
      projectToEl(anchors.axisZ, axisZLabelRef.current, -42, -10, 16, 110, 16, 40);
    }

    let frameId = 0;
    let renderBusy = false;
    let renderDirty = false;
    let transitioning = false;
    let lastTime = performance.now();

    function afterDraw(cb: () => void) {
      const gl = renderer.getContext() as WebGL2RenderingContext;
      if (gl && typeof gl.fenceSync === 'function') {
        const sync = gl.fenceSync(gl.SYNC_GPU_COMMANDS_COMPLETE, 0);
        gl.flush();
        const poll = () => {
          const state = sync && gl.getSyncParameter(sync, gl.SYNC_STATUS);
          if (state === gl.UNSIGNALED) {
            frameId = window.setTimeout(poll, 8);
          } else {
            if (sync) gl.deleteSync(sync);
            frameId = window.setTimeout(cb, 45);
          }
        };
        frameId = window.setTimeout(poll, 8);
      } else {
        frameId = window.setTimeout(cb, 60);
      }
    }

    function requestRender() {
      if (renderBusy) {
        renderDirty = true;
        return;
      }
      renderBusy = true;
      frameId = requestAnimationFrame((now) => {
        renderDirty = false;
        const dt = Math.min(0.1, (now - lastTime) / 1000);
        lastTime = now;

        if (transitioning) {
          const alpha = 1 - Math.exp(-8 * dt);
          camera.position.lerp(_targetPos, alpha);
          controls.target.lerp(_targetLook, alpha);
          if (
            camera.position.distanceTo(_targetPos) < 0.03 &&
            controls.target.distanceTo(_targetLook) < 0.03
          ) {
            camera.position.copy(_targetPos);
            controls.target.copy(_targetLook);
            transitioning = false;
          }
        }

        controls.update();
        renderer.render(scene, camera);
        updateProjectedOverlays();

        const done = () => {
          renderBusy = false;
          if (renderDirty || transitioning) {
            requestRender();
          }
        };
        if (isSoftwareGl) afterDraw(done);
        else done();
      });
    }

    function applyCameraPreset(preset: CameraPreset) {
      if (preset === 'top') {
        _targetPos.set(0.05, 7.6, 0.85);
        _targetLook.set(0.0, -0.3, 0.0);
      } else if (preset === 'cross-section') {
        _targetPos.set(0.0, 0.9, 6.8);
        _targetLook.set(0.0, -0.1, 0.0);
      } else {
        _targetPos.set(5.25, 3.35, 6.65);
        _targetLook.set(0.0, 0.05, 0.0);
      }
      transitioning = true;
      requestRender();
    }

    controls.addEventListener('start', () => {
      transitioning = false;
    });
    controls.addEventListener('change', () => {
      requestRender();
    });

    // Click raycasting on fault node vs emerald curve
    const raycaster = new THREE.Raycaster();
    const pointer = new THREE.Vector2();
    let downX = 0;
    let downY = 0;

    const onPointerDown = (e: PointerEvent) => {
      downX = e.clientX;
      downY = e.clientY;
    };
    const onPointerUp = (e: PointerEvent) => {
      if (Math.hypot(e.clientX - downX, e.clientY - downY) > 6) return; // drag orbit, not click
      const rect = renderer.domElement.getBoundingClientRect();
      pointer.x = ((e.clientX - rect.left) / rect.width) * 2 - 1;
      pointer.y = -((e.clientY - rect.top) / rect.height) * 2 + 1;
      raycaster.setFromCamera(pointer, camera);
      const hits = raycaster.intersectObjects(clickables, false);
      if (hits.length > 0) {
        const role = hits[0].object.userData.role;
        if (role === 'v1') propsRef.current.onSelectV1Fault();
        else if (role === 'v2') propsRef.current.onSelectV2Curve();
      }
    };
    renderer.domElement.addEventListener('pointerdown', onPointerDown);
    renderer.domElement.addEventListener('pointerup', onPointerUp);

    const resizeObserver = new ResizeObserver((entries) => {
      for (const entry of entries) {
        const w = Math.max(280, entry.contentRect.width);
        const h = Math.max(260, entry.contentRect.height);
        camera.aspect = w / h;
        camera.updateProjectionMatrix();
        renderer.setSize(w, h);
        requestRender();
      }
    });
    resizeObserver.observe(mount);

    sceneApiRef.current = {
      rebuildData: () => {
        rebuildData();
        requestRender();
      },
      applyCameraPreset,
      requestRender,
    };

    rebuildData();
    if (!isSoftwareGl) {
      renderer.compile(scene, camera);
    }
    requestRender();

    return () => {
      window.cancelAnimationFrame(frameId);
      window.clearTimeout(frameId);
      resizeObserver.disconnect();
      renderer.domElement.removeEventListener('pointerdown', onPointerDown);
      renderer.domElement.removeEventListener('pointerup', onPointerUp);
      controls.dispose();
      disposeGroup(surfaceGroup);
      disposeGroup(v2Group);
      disposeGroup(v1Group);
      disposeGroup(baselineGroup);
      disposeGroup(phaseStemGroup);
      disposeGroup(gridGroup);
      renderer.dispose();
      if (renderer.domElement.parentNode === mount) {
        mount.removeChild(renderer.domElement);
      }
      sceneApiRef.current = null;
    };
  }, []);

  // Re-sync 3D geometry when mathematical parameters, step, toggles, or run change
  useEffect(() => {
    sceneApiRef.current?.rebuildData();
  }, [config.twinType, config.manifoldTitle, params.p1, params.p2, step, viewMode, showOracle, showV2, showV1, showBaseline]);

  const handlePresetClick = (preset: CameraPreset) => {
    setCameraPreset(preset);
    sceneApiRef.current?.applyCameraPreset(preset);
  };

  return (
    <div
      ref={containerRef}
      className="relative flex flex-col bg-[#151719] rounded-[3px] border border-[#2C3136] overflow-hidden select-none"
      data-testid="digital-twin-viewport"
      data-twin-type={config.twinType}
      data-step={step}
    >
      {/* Top Control Strip inside dark viewport */}
      <div className="flex flex-wrap items-center justify-between gap-2 px-3 py-2 border-b border-[#2C3136] bg-[#1B1E21] z-20">
        <div className="flex items-center gap-1.5">
          <span className="text-[11px] font-medium text-[#A8A29E] mr-1">View:</span>
          {(
            [
              { id: 'surface', label: '3D Surface Mesh' },
              { id: 'isoline', label: 'Isoline' },
              { id: 'phase', label: 'Phase Space' },
            ] as const
          ).map((mode) => (
            <button
              key={mode.id}
              type="button"
              onClick={() => onViewModeChange(mode.id)}
              className={`px-2.5 py-1 text-[11px] font-medium rounded-[3px] border transition-colors whitespace-nowrap shrink-0 ${
                viewMode === mode.id
                  ? 'bg-[#2E3339] text-[#F6F4EF] border-[#525860]'
                  : 'bg-transparent text-[#A8A29E] border-transparent hover:text-[#F6F4EF] hover:bg-[#23272B]'
              }`}
            >
              {mode.label}
            </button>
          ))}
        </div>

        <div className="flex items-center gap-1">
          <span className="text-[11px] font-medium text-[#A8A29E] mr-1">Camera:</span>
          {(
            [
              { id: 'orbit', label: 'Orbit' },
              { id: 'top', label: 'Top' },
              { id: 'cross-section', label: 'Cross-Section' },
              { id: 'reset', label: 'Reset View' },
            ] as const
          ).map((cam) => (
            <button
              key={cam.id}
              type="button"
              onClick={() => handlePresetClick(cam.id)}
              className={`px-2 py-1 text-[11px] font-medium rounded-[3px] border transition-colors whitespace-nowrap shrink-0 ${
                cameraPreset === cam.id && cam.id !== 'reset'
                  ? 'bg-[#2E3339] text-[#F6F4EF] border-[#525860]'
                  : 'bg-transparent text-[#A8A29E] border-[#2C3136] hover:text-[#F6F4EF] hover:bg-[#23272B]'
              }`}
            >
              {cam.label}
            </button>
          ))}
        </div>
      </div>

      {/* Main WebGL Stage */}
      <div className="relative h-[340px] sm:h-[360px] w-full bg-[#151719] overflow-hidden cursor-grab active:cursor-grabbing">
        <div ref={canvasMountRef} className="absolute inset-0 w-full h-full" />

        {/* Floating Layer Visibility Toggles (top-left, solid rgba bg - NO backdrop-filter over WebGL) */}
        <div className="absolute top-2.5 left-2.5 z-10 flex flex-col gap-1 rounded-[3px] bg-[#151719]/92 border border-[#2C3136] px-2 py-1.5 text-[10.5px] text-[#E7E5E4]">
          <label className="flex items-center gap-1.5 cursor-pointer hover:text-white whitespace-nowrap">
            <input
              type="checkbox"
              checked={showOracle}
              onChange={(e) => onToggleOracle(e.target.checked)}
              className="accent-[#D99B26] w-3 h-3 rounded-[2px]"
            />
            <span>Show Paper Theoretical Oracle (Gold)</span>
          </label>
          <label className="flex items-center gap-1.5 cursor-pointer hover:text-white whitespace-nowrap">
            <input
              type="checkbox"
              checked={showV2}
              onChange={(e) => onToggleV2(e.target.checked)}
              className="accent-[#22C55E] w-3 h-3 rounded-[2px]"
            />
            <span>Show Example Twin (Green)</span>
          </label>
          <label className="flex items-center gap-1.5 cursor-pointer hover:text-white whitespace-nowrap">
            <input
              type="checkbox"
              checked={showV1}
              onChange={(e) => onToggleV1(e.target.checked)}
              className="accent-[#EF4444] w-3 h-3 rounded-[2px]"
            />
            <span>Show v1 Buggy Ghost (Red)</span>
          </label>
        </div>

        {/* 2D-Projected Floating 3D Landmark Labels */}
        <div
          ref={oracleLabelRef}
          className="pointer-events-none absolute top-0 left-0 z-10 text-[11px] leading-tight font-medium text-[#EAB949] whitespace-pre-line drop-shadow-[0_1px_2px_rgba(0,0,0,0.9)]"
        >
          {config.oracleLabel}
        </div>

        <button
          type="button"
          onClick={onSelectV1Fault}
          ref={faultLabelRef as unknown as React.RefObject<HTMLButtonElement>}
          title="Click to inspect Attempt v1 fault line in Code Alignment Trace"
          className="absolute top-0 left-0 z-10 text-left text-[11px] leading-tight font-medium text-[#F87171] hover:text-[#FCA5A5] whitespace-pre-line drop-shadow-[0_1px_2px_rgba(0,0,0,0.95)] cursor-pointer transition-colors"
        >
          {config.faultLabel}
        </button>

        <button
          type="button"
          onClick={onSelectV2Curve}
          ref={v2LabelRef as unknown as React.RefObject<HTMLButtonElement>}
          title="Click to inspect Attempt v2 repaired line in Code Alignment Trace"
          className="absolute top-0 left-0 z-10 text-left text-[11px] leading-tight font-medium text-[#4ADE80] hover:text-[#86EFAC] whitespace-pre-line drop-shadow-[0_1px_2px_rgba(0,0,0,0.95)] cursor-pointer transition-colors"
        >
          {config.v2Label}
        </button>

        {/* Axis labels projected to edges */}
        <div
          ref={axisXLabelRef}
          className="pointer-events-none absolute top-0 left-0 z-0 text-[10px] font-medium text-[#D6D3D1] tracking-tight"
        >
          {config.xLabel}
        </div>
        <div
          ref={axisYLabelRef}
          className="pointer-events-none absolute top-0 left-0 z-0 text-[10px] font-medium text-[#D6D3D1] tracking-tight"
        >
          {config.yLabel}
        </div>
        <div
          ref={axisZLabelRef}
          className="pointer-events-none absolute top-0 left-0 z-0 text-[10px] font-medium text-[#D6D3D1] tracking-tight whitespace-nowrap"
        >
          {config.zLabel}
        </div>

        {/* Floating Live Telemetry Card anchored near active marker */}
        <div
          ref={tooltipCardRef}
          className="pointer-events-none absolute top-0 left-0 z-10 w-fit max-w-[calc(100%-24px)] rounded-[3px] bg-[#151719]/94 border border-[#3B4046] px-2.5 py-1.5 font-mono text-[9.5px] leading-[1.45] text-[#E7E5E4] shadow-lg"
        >
          <div className="font-semibold text-[#FFFFFF] tabular-nums sm:whitespace-nowrap">{sample.activeReadoutPrimary}</div>
          <div className="text-[#D6D3D1] tabular-nums sm:whitespace-nowrap">{sample.activeReadoutSecondary}</div>
          <div className="mt-0.5 text-[#4ADE80] tabular-nums sm:whitespace-nowrap">
            Mathematical Divergence: {formatSci(sample.divergence)}{' '}
            <span>{sample.withinTolerance ? '(Within Tolerance ✓)' : '(Check Bound)'}</span>
          </div>
        </div>
      </div>
    </div>
  );
};
