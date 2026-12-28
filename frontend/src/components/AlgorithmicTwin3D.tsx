import React, { useEffect, useRef, useState } from 'react';
import {RotateCcw, Move3d} from 'lucide-react'
import * as THREE from 'three';
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';
import { RoomEnvironment } from 'three/addons/environments/RoomEnvironment.js';
import type {
  CameraPreset,
  TwinTelemetryConfig,
  TwinViewMode,
} from '../types/contracts';
import {
  TWIN_GRID_SIZE,
  buildTrajectories,
  evaluateSurfaceHeight,
  type TwinParams,
} from '../math/twins';

interface AlgorithmicTwin3DProps {
  config: TwinTelemetryConfig;
  params: TwinParams;
  step: number;
  viewMode: TwinViewMode;
  showOracle: boolean;
  showV2: boolean;
  showV1: boolean;
  onSelectV1Fault: () => void;
  onSelectV2Curve: () => void;
}

const _projVec = new THREE.Vector3();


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
  viewMode,
  showOracle,
  showV2,
  showV1,
  onSelectV1Fault,
  onSelectV2Curve,
}) => {
  const canvasMountRef = useRef<HTMLDivElement | null>(null);
  const [cameraPreset, setCameraPreset] = useState<CameraPreset|null>('orbit');

  // Projected label DOM refs so camera updates never trigger 60Hz React state updates
  const faultLabelRef = useRef<HTMLButtonElement | null>(null);
  const v2LabelRef = useRef<HTMLButtonElement | null>(null);
  const axisXLabelRef = useRef<HTMLDivElement | null>(null);
  const axisYLabelRef = useRef<HTMLDivElement | null>(null);
  const axisZLabelRef = useRef<HTMLDivElement | null>(null);

  // Latest props stored in refs for stable WebGL lifecycle
  const propsRef = useRef({
    config,
    params,
    step,
    viewMode,
    showOracle,
    showV2,
    showV1,
    onSelectV1Fault,
    onSelectV2Curve,
  });
  propsRef.current = {
    config,
    params,
    step,
    viewMode,
    showOracle,
    showV2,
    showV1,
    onSelectV1Fault,
    onSelectV2Curve,
  };

  // Imperative handles exposed from mount effect
  const sceneApiRef = useRef<{
    rebuildData: () => void;
    moveMarker: (step:number) => void;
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
    scene.background = new THREE.Color('#0d1932');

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
    const room = new RoomEnvironment();
    const environment = pmrem.fromScene(room, 0.04);
    scene.environment = environment.texture;
    room.dispose();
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

    const _targetPos = new THREE.Vector3();
    const _targetLook = new THREE.Vector3();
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
    const floorGrid = new THREE.GridHelper(gridSize, 10, 0x395680, 0x263959);
    floorGrid.position.set(0, baseFloorY, 0);
    gridGroup.add(floorGrid);

    // Back walls gridlines (Z = -2.2 and X = -2.2)
    const wallLineMat = new THREE.LineBasicMaterial({ color: 0x22375a, transparent: true, opacity: 0.72 });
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
    const axisMat = new THREE.LineBasicMaterial({ color: 0x5678a8 });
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
    const phaseStemGroup = new THREE.Group();

    scene.add(surfaceGroup, v2Group, v1Group, phaseStemGroup);

    // Interactive anchor positions for 2D overlay labels
    const anchors = {
      fault: new THREE.Vector3(-1.5, 1.3, 0.0),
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

    // Playback only moves the marker. Keep the surface, lines and GPU buffers
    // intact until a view or a mathematical parameter changes.
    let moveMarker: (step: number) => void = () => {};
    function rebuildData() {
      const state = propsRef.current;
      const { twinType } = state.config;
      const { params: curParams, step: curStep, viewMode: curView } = state;

      disposeGroup(surfaceGroup);
      disposeGroup(v2Group);
      disposeGroup(v1Group);
      disposeGroup(phaseStemGroup);
      clickables.length = 0;

      // 1. Theoretical Oracle Surface (Blue to cyan)
      const segs = TWIN_GRID_SIZE;
      const positions: number[] = [];
      const colors: number[] = [];
      const indices: number[] = [];
      const gridLineVerts: number[] = [];
      const lowColor = new THREE.Color('#132d89');
      const midColor = new THREE.Color('#2768eb');
      const highColor = new THREE.Color('#69f1ff');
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
          metalness: 0.04,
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
        color: 0x67c7ff,
        transparent: true,
        opacity: curView === 'isoline' ? 0.85 : 0.55,
      });
      surfaceGroup.add(new THREE.LineSegments(wireGeo, wireMat));
      surfaceGroup.visible = state.showOracle;

      // 2. Build Trajectories
      const traj = buildTrajectories(twinType, curParams);
      const safeStep = Math.max(0, Math.min(traj.length - 1, Math.round(curStep)));

      const v2Vecs = traj.map((p) => new THREE.Vector3(worldX(p.u), worldY(p.yV2) + 0.04, worldZ(p.v)));
      const v1Vecs = traj.map((p) => new THREE.Vector3(worldX(p.u), worldY(p.yV1) + 0.05, worldZ(p.v)));

      // Emerald Example Twin (Repaired v2)
      const v2Curve = new THREE.CatmullRomCurve3(v2Vecs);
      const v2TubeGeo = new THREE.TubeGeometry(v2Curve, 80, 0.032, 8, false);
      const v2TubeMat = new THREE.MeshBasicMaterial({
        color: 0x39f5cb, toneMapped: false,
      });
      const v2Tube = new THREE.Mesh(v2TubeGeo, v2TubeMat);
      v2Tube.userData.role = 'v2';
      v2Group.add(v2Tube);
      clickables.push(v2Tube);

      // Glowing active marker sphere at step t
      const activePos = v2Vecs[safeStep];
      const markerGeo = new THREE.SphereGeometry(0.088, 16, 16);
      const markerMat = new THREE.MeshStandardMaterial({
        color: 0x69ffdf,
        emissive: 0x23e2b7,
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
        color: 0x23e2b7,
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
      const dropMat = new THREE.LineDashedMaterial({ color: 0x23e2b7, dashSize: 0.08, gapSize: 0.06, opacity: 0.6, transparent: true });
      const dropLine = new THREE.Line(dropGeo, dropMat);
      dropLine.computeLineDistances();
      v2Group.add(dropLine);

      v2Group.visible = state.showV2;
      moveMarker = (current) => {
        const index = Math.max(0, Math.min(v2Vecs.length-1, Math.round(current)));
        const point = v2Vecs[index];
        marker.position.copy(point);
        halo.position.copy(point);
        const position = dropGeo.getAttribute('position');
        position.setXYZ(0,point.x,point.y,point.z);
        position.setXYZ(1,point.x,baseFloorY,point.z);
        position.needsUpdate = true;
        dropGeo.computeBoundingSphere();
        const distances = dropGeo.getAttribute('lineDistance');
        distances.setX(1,Math.abs(point.y-baseFloorY));
        distances.needsUpdate = true;
        anchors.v2Text.copy(v2Vecs[Math.max(8,Math.floor(index*.55))]);
      };
      moveMarker(safeStep);

      // Crimson v1 Buggy Ghost (dashed trajectory + NaN fracture marker)
      const v1LineGeo = new THREE.BufferGeometry().setFromPoints(v1Vecs);
      const v1LineMat = new THREE.LineDashedMaterial({
        color: 0xff576b,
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
      const spikeMat = new THREE.LineDashedMaterial({ color: 0xff576b, dashSize: 0.09, gapSize: 0.06, opacity: 0.5, transparent: true });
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

      // Phase-space gradient vector stems
      if (curView === 'phase' && state.showV2) {
        const stemPts: number[] = [];
        for (let i = 0; i < traj.length; i += 6) {
          const p = v2Vecs[i];
          stemPts.push(p.x, baseFloorY, p.z, p.x, p.y, p.z);
        }
        const stemGeo = new THREE.BufferGeometry();
        stemGeo.setAttribute('position', new THREE.Float32BufferAttribute(stemPts, 3));
        const stemMat = new THREE.LineBasicMaterial({ color: 0x23e2b7, transparent: true, opacity: 0.45 });
        phaseStemGroup.add(new THREE.LineSegments(stemGeo, stemMat));
      }
    }

    function updateProjectedOverlays() {
      const cw = renderer.domElement.clientWidth || 640;
      const ch = renderer.domElement.clientHeight || 400;
      const state = propsRef.current;

      const projectToEl = (
        worldPos: THREE.Vector3,
        el: HTMLElement | null,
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
        const sx = Math.max(minX, Math.min(cw - Math.max(maxRight, el.offsetWidth + 6), (_projVec.x * 0.5 + 0.5) * cw + offsetX));
        const sy = Math.max(minY, Math.min(ch - maxBottom, (-_projVec.y * 0.5 + 0.5) * ch + offsetY));
        el.style.transform = `translate3d(${sx.toFixed(1)}px, ${sy.toFixed(1)}px, 0)`;
        el.style.opacity = '1';
      };

      if (faultLabelRef.current) {
        faultLabelRef.current.style.display = state.showV1 ? 'block' : 'none';
        projectToEl(anchors.fault, faultLabelRef.current, 13, -26, 8, 75, 8, 38);
      }
      if (v2LabelRef.current) {
        v2LabelRef.current.style.display = state.showV2 ? 'block' : 'none';
        projectToEl(anchors.v2Text, v2LabelRef.current, -78, 17, 10, 91, 48, 36);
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
      setCameraPreset(null);
      transitioning = false;
    });
    controls.addEventListener('change', () => {
      requestRender();
    });

    // Click raycasting on fault node vs emerald curve
    const raycaster = new THREE.Raycaster();
    raycaster.params.Line.threshold = 0.06;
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
      const hits = raycaster.intersectObjects(clickables.filter(o=>o.parent?.visible), false);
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
        const w = Math.max(1, entry.contentRect.width);
        const h = Math.max(260, entry.contentRect.height);
        camera.aspect = w / h;
        camera.fov = Math.max(40, 2 * Math.atan(0.42 / camera.aspect) * 180 / Math.PI);
        camera.updateProjectionMatrix();
        renderer.setSize(w, h, false);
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
      moveMarker: current => {moveMarker(current); requestRender()},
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
      disposeGroup(phaseStemGroup);
      disposeGroup(gridGroup);
      environment.dispose();
      renderer.dispose();
      if (renderer.domElement.parentNode === mount) {
        mount.removeChild(renderer.domElement);
      }
      sceneApiRef.current = null;
    };
  }, []);

  useEffect(() => { sceneApiRef.current?.moveMarker(step) },[step]);

  useEffect(() => {
    sceneApiRef.current?.rebuildData();
  }, [config.twinType, config.manifoldTitle, params.p1, params.p2, viewMode, showOracle, showV2, showV1]);

  const handlePresetClick = (preset: CameraPreset) => {
    setCameraPreset(preset==='reset'?'orbit':preset);
    sceneApiRef.current?.applyCameraPreset(preset);
  };


  return <div className="demo-view" data-testid="digital-twin-viewport" data-twin-type={config.twinType} data-step={step}>
    <div className="demo-camera">
      <span><Move3d size={15}/> Drag to rotate</span>
      <div>
        {([['orbit','Orbit'],['top','Top'],['cross-section','Side']] as const).map(([id,label])=>
          <button key={id} aria-pressed={cameraPreset===id} onClick={()=>handlePresetClick(id)}>{label}</button>)}
        <button title="Reset view" aria-label="Reset view" onClick={()=>handlePresetClick('reset')}><RotateCcw size={14}/></button>
      </div>
    </div>
    <div className="demo-stage">
      <div ref={canvasMountRef} className="absolute inset-0" role="img" aria-label={config.equationShort}/>
      <button ref={faultLabelRef} className="fault-marker" title={config.faultLabel+' · View code'} onClick={onSelectV1Fault}>v1 Draft</button>
      <button ref={v2LabelRef} className="repair-marker" title={config.v2Label+' · View code'} onClick={onSelectV2Curve}>v2 Repaired</button>
      <div ref={axisXLabelRef} title={config.xLabel}>{config.xLabel.split(' (')[0]}</div>
      <div ref={axisYLabelRef} title={config.yLabel}>{config.yLabel.split(' (')[0]}</div>
      <div ref={axisZLabelRef} title={config.zLabel}>{config.zLabel}</div>
    </div>
  </div>
}
