import {
  useCallback,
  useEffect,
  useId,
  useMemo,
  useRef,
  useState,
  type KeyboardEvent,
} from 'react';
import * as THREE from 'three';
import { OrbitControls } from 'three/examples/jsm/controls/OrbitControls.js';
import { GLTFLoader } from 'three/examples/jsm/loaders/GLTFLoader.js';
import { DRACOLoader } from 'three/examples/jsm/loaders/DRACOLoader.js';
import { OBJLoader } from 'three/examples/jsm/loaders/OBJLoader.js';
import { RoomEnvironment } from 'three/examples/jsm/environments/RoomEnvironment.js';
import {
  ArrowLeft,
  Box,
  ChevronRight,
  Crosshair,
  Eye,
  FileText,
  Focus,
  Grid3x3,
  Layers,
  Maximize2,
  Minimize2,
  Pin,
  RotateCcw,
  RotateCw,
  Sparkles,
  X,
} from 'lucide-react';
import type { ComposantVue, PageDetailArme } from '../types/armurerie';
import { findObjectByBlenderName } from '../utils/blenderNodeMatcher';
import ComponentTree from './ComponentTree';

interface Viewer3DProps {
  arme: PageDetailArme;
  selectedId: string | null;
  selectedComponent?: ComposantVue | null;
  hoveredId: string | null;
  inspectionStack: ComposantVue[];
  showFloatingSpecCard?: boolean;
  onSelectComponent: (comp: ComposantVue | null) => void;
  onHoverComponent: (id: string | null) => void;
  onIsolateComponent: (comp: ComposantVue) => void;
  onBreadcrumbNavigate: (depthIndex: number) => void; // -1 = arme complète
}

interface TooltipInfo {
  x: number;
  y: number;
  comp: ComposantVue;
}

const CYAN_HIGHLIGHT = new THREE.Color('#22d3ee');
const AMBER_SELECTED = new THREE.Color('#f59e0b');
const BLACK_COLOR = new THREE.Color('#000000');

function hasWebGLSupport(): boolean {
  try {
    const canvas = document.createElement('canvas');
    return Boolean(canvas.getContext('webgl2') || canvas.getContext('webgl'));
  } catch {
    return false;
  }
}

function prefersReducedMotion(): boolean {
  return (
    typeof window !== 'undefined' &&
    Boolean(window.matchMedia?.('(prefers-reduced-motion: reduce)').matches)
  );
}

function cloneMaterialsOnScene(root: THREE.Object3D): void {
  root.traverse((obj) => {
    const mesh = obj as THREE.Mesh;
    if (!mesh.isMesh || !mesh.material) return;
    const cloneOne = (mat: THREE.Material) => {
      const cloned = mat.clone();
      const std = cloned as THREE.MeshStandardMaterial;
      if (std.isMeshStandardMaterial && std.envMapIntensity === 1 && (std.metalness > 0.3 || std.map)) {
        std.envMapIntensity = 1.1;
      }
      cloned.userData = {
        ...cloned.userData,
        origEmissive: std.emissive ? std.emissive.clone() : BLACK_COLOR.clone(),
        origEmissiveIntensity: std.emissiveIntensity ?? 0,
        origTransparent: cloned.transparent,
        origOpacity: cloned.opacity,
        origDepthWrite: cloned.depthWrite,
      };
      return cloned;
    };
    if (Array.isArray(mesh.material)) {
      mesh.material = mesh.material.map(cloneOne);
    } else {
      mesh.material = cloneOne(mesh.material);
    }
  });
}

function saveOriginalPositions(root: THREE.Object3D): void {
  root.traverse((obj) => {
    if (!obj.userData.origPos) {
      obj.userData.origPos = obj.position.clone();
    }
  });
}

function createHotspotGroup(
  targetBox: THREE.Box3,
  items: ComposantVue[],
): { group: THREE.Group; meshToComp: Map<THREE.Object3D, ComposantVue> } {
  const group = new THREE.Group();
  group.name = '__hotspots__';
  const meshToComp = new Map<THREE.Object3D, ComposantVue>();
  const center = new THREE.Vector3();
  const size = new THREE.Vector3();
  targetBox.getCenter(center);
  targetBox.getSize(size);
  const radius = Math.max(size.length() * 0.45, 0.4);

  items.forEach((comp, idx) => {
    const angle = (idx / Math.max(1, items.length)) * Math.PI * 2;
    const px = center.x + Math.cos(angle) * radius * 0.7;
    const py = center.y + ((idx % 2 === 0 ? 1 : -1) * radius * 0.25);
    const pz = center.z + Math.sin(angle) * radius * 0.45;

    const mat = new THREE.MeshStandardMaterial({
      color: '#38bdf8',
      emissive: '#0284c7',
      emissiveIntensity: 0.4,
      roughness: 0.25,
      metalness: 0.3,
    });
    mat.userData = {
      origEmissive: new THREE.Color('#0284c7'),
      origEmissiveIntensity: 0.4,
      origTransparent: false,
      origOpacity: 1,
      origDepthWrite: true,
    };

    const sphere = new THREE.Mesh(
      new THREE.SphereGeometry(Math.max(radius * 0.055, 0.03), 16, 16),
      mat,
    );
    sphere.position.set(px, py, pz);
    sphere.userData.origPos = sphere.position.clone();
    sphere.userData.componentId = comp.identifiant;
    group.add(sphere);
    meshToComp.set(sphere, comp);
  });

  return { group, meshToComp };
}

export default function Viewer3D({
  arme,
  selectedId,
  selectedComponent,
  hoveredId,
  inspectionStack,
  showFloatingSpecCard = false,
  onSelectComponent,
  onHoverComponent,
  onIsolateComponent,
  onBreadcrumbNavigate,
}: Viewer3DProps) {
  const sceneId = useId();
  const floatingTreeId = useId();
  const containerRef = useRef<HTMLDivElement | null>(null);
  const wrapperRef = useRef<HTMLDivElement | null>(null);
  const toolbarRef = useRef<HTMLDivElement | null>(null);
  const hoverCloseTimerRef = useRef<number | null>(null);

  const [webglOk] = useState<boolean>(() => hasWebGLSupport());
  const [status, setStatus] = useState<'loading' | 'loaded' | 'error'>('loading');
  const [wireframe, setWireframe] = useState(false);
  const [autoRotate, setAutoRotate] = useState(false);
  const [explodeFactor, setExplodeFactor] = useState(0);
  const [transparentParent, setTransparentParent] = useState(true);
  const [isFullscreen, setIsFullscreen] = useState(false);
  const [isMonolithicFallback, setIsMonolithicFallback] = useState(false);
  const [hasBlenderExplodeAnim, setHasBlenderExplodeAnim] = useState(false);
  const [tooltip, setTooltip] = useState<TooltipInfo | null>(null);

  // État du cadre d'arborescence flottant en survol (actif en mode normal ET en plein écran)
  const [treeHovered, setTreeHovered] = useState(false);
  const [treePinned, setTreePinned] = useState(false);
  const [fsHudSpecOpen, setFsHudSpecOpen] = useState(true);

  const isTreeOpen = treeHovered || treePinned;

  const openTreeOnHover = useCallback(() => {
    if (hoverCloseTimerRef.current !== null) {
      window.clearTimeout(hoverCloseTimerRef.current);
      hoverCloseTimerRef.current = null;
    }
    setTreeHovered(true);
  }, []);

  const scheduleTreeClose = useCallback(() => {
    if (hoverCloseTimerRef.current !== null) {
      window.clearTimeout(hoverCloseTimerRef.current);
    }
    hoverCloseTimerRef.current = window.setTimeout(() => {
      setTreeHovered(false);
      hoverCloseTimerRef.current = null;
    }, 180);
  }, []);

  useEffect(() => {
    return () => {
      if (hoverCloseTimerRef.current !== null) {
        window.clearTimeout(hoverCloseTimerRef.current);
      }
    };
  }, []);

  const isolatedComp = inspectionStack.length > 0 ? inspectionStack[inspectionStack.length - 1] : null;
  const activeHudComp = selectedComponent ?? isolatedComp;
  const activeLevelItems: ComposantVue[] = useMemo(() => {
    if (!isolatedComp) return arme.fichesComposants;
    return isolatedComp.sousPieces.length > 0 ? isolatedComp.sousPieces : [isolatedComp];
  }, [arme.fichesComposants, isolatedComp]);

  const stateRef = useRef({
    selectedId,
    hoveredId,
    wireframe,
    autoRotate,
    explodeFactor,
    transparentParent,
    activeLevelItems,
    isolatedComp,
  });
  stateRef.current = {
    selectedId,
    hoveredId,
    wireframe,
    autoRotate,
    explodeFactor,
    transparentParent,
    activeLevelItems,
    isolatedComp,
  };

  const callbacksRef = useRef({
    onSelectComponent,
    onHoverComponent,
    onIsolateComponent,
  });
  callbacksRef.current = { onSelectComponent, onHoverComponent, onIsolateComponent };

  const threeRef = useRef<{
    scene: THREE.Scene;
    camera: THREE.PerspectiveCamera;
    renderer: THREE.WebGLRenderer;
    controls: OrbitControls;
    modelRoot: THREE.Object3D | null;
    hotspotGroup: THREE.Group | null;
    nodeMap: Map<string, THREE.Object3D>;
    meshToComp: Map<THREE.Object3D, ComposantVue>;
    compById: Map<string, ComposantVue>;
    parentShellMeshes: Set<THREE.Object3D>;
    cameraGoal: { pos: THREE.Vector3; target: THREE.Vector3 } | null;
    explodeMixer: THREE.AnimationMixer | null;
    explodeAction: THREE.AnimationAction | null;
    explodeDuration: number;
  } | null>(null);

  const activeModelUrl = useMemo(() => {
    if (isolatedComp && isolatedComp.urlModeleSpecifique) {
      return isolatedComp.urlModeleSpecifique.startsWith('/')
        ? isolatedComp.urlModeleSpecifique
        : `/${isolatedComp.urlModeleSpecifique}`;
    }
    const raw = arme.scene3D.urlModele;
    return raw.startsWith('/') ? raw : `/${raw}`;
  }, [arme.scene3D.urlModele, isolatedComp]);

  const activeFormat = isolatedComp?.urlModeleSpecifique
    ? isolatedComp.urlModeleSpecifique.toLowerCase().endsWith('.obj')
      ? 'OBJ'
      : 'GLB'
    : arme.scene3D.formatWeb;

  const fitCameraToVisible = useCallback((instant = false) => {
    const ctx = threeRef.current;
    if (!ctx || !ctx.modelRoot) return;
    ctx.modelRoot.updateMatrixWorld(true);
    const box = new THREE.Box3();
    ctx.modelRoot.traverse((obj) => {
      const mesh = obj as THREE.Mesh;
      if (mesh.isMesh && mesh.visible) {
        box.expandByObject(mesh);
      }
    });
    if (box.isEmpty()) {
      box.setFromObject(ctx.modelRoot);
    }
    const center = new THREE.Vector3();
    const size = new THREE.Vector3();
    box.getCenter(center);
    box.getSize(size);
    const maxDim = Math.max(size.x, size.y, size.z, 0.25);
    const fov = (ctx.camera.fov * Math.PI) / 180;
    const dist = (maxDim / (2 * Math.tan(fov / 2))) * 1.42;
    const offsetDir = new THREE.Vector3(0.55, 0.32, 1.0).normalize();
    const targetPos = center.clone().add(offsetDir.multiplyScalar(dist));

    ctx.camera.near = Math.max(dist / 200, 0.005);
    ctx.camera.far = Math.max(dist * 30, 50);
    ctx.camera.updateProjectionMatrix();

    if (instant || prefersReducedMotion()) {
      ctx.camera.position.copy(targetPos);
      ctx.controls.target.copy(center);
      ctx.controls.update();
      ctx.cameraGoal = null;
    } else {
      ctx.cameraGoal = { pos: targetPos, target: center };
    }
  }, []);

  const syncHierarchyAndVisibility = useCallback(
    (instantCamera = false) => {
      const ctx = threeRef.current;
      if (!ctx || !ctx.modelRoot) return;
      const { activeLevelItems: items, isolatedComp: isolated } = stateRef.current;

      ctx.modelRoot.traverse((obj) => {
        if (obj.userData.origPos) {
          obj.position.copy(obj.userData.origPos as THREE.Vector3);
        }
      });

      if (ctx.hotspotGroup) {
        ctx.scene.remove(ctx.hotspotGroup);
        ctx.hotspotGroup = null;
      }

      ctx.nodeMap.clear();
      ctx.meshToComp.clear();
      ctx.compById.clear();
      ctx.parentShellMeshes.clear();

      let activeRoot: THREE.Object3D = ctx.modelRoot;
      let isolatedFoundInModel = false;
      if (isolated && !isolated.urlModeleSpecifique) {
        const node = findObjectByBlenderName(ctx.modelRoot, isolated.nomNoeud3D);
        if (node) {
          activeRoot = node;
          isolatedFoundInModel = true;
        }
      } else if (!isolated) {
        isolatedFoundInModel = true;
      }

      if (isolated && !isolated.urlModeleSpecifique && isolatedFoundInModel) {
        ctx.modelRoot.traverse((obj) => {
          const m = obj as THREE.Mesh;
          if (m.isMesh) m.visible = false;
        });
        activeRoot.traverse((obj) => {
          const m = obj as THREE.Mesh;
          if (m.isMesh) m.visible = true;
        });
      } else {
        ctx.modelRoot.traverse((obj) => {
          const m = obj as THREE.Mesh;
          if (m.isMesh) m.visible = true;
        });
      }

      let matchedNodes = 0;
      const childSubtreeMeshes = new Set<THREE.Object3D>();
      for (const comp of items) {
        ctx.compById.set(comp.identifiant, comp);
        const targetNode = findObjectByBlenderName(activeRoot, comp.nomNoeud3D);
        if (targetNode) {
          matchedNodes += 1;
          ctx.nodeMap.set(comp.identifiant, targetNode);
          targetNode.traverse((obj) => {
            const m = obj as THREE.Mesh;
            if (m.isMesh) {
              ctx.meshToComp.set(m, comp);
              childSubtreeMeshes.add(m);
            }
          });
        }
      }

      if (isolated && isolated.sousPieces.length > 0 && isolatedFoundInModel) {
        activeRoot.traverse((obj) => {
          const m = obj as THREE.Mesh;
          if (m.isMesh && !childSubtreeMeshes.has(m)) {
            ctx.parentShellMeshes.add(m);
          }
        });
      }

      if (matchedNodes === 0 && items.length > 0) {
        setIsMonolithicFallback(true);
        const box = new THREE.Box3().setFromObject(activeRoot);
        const { group, meshToComp } = createHotspotGroup(box, items);
        ctx.hotspotGroup = group;
        ctx.scene.add(group);
        for (const [m, comp] of meshToComp.entries()) {
          ctx.meshToComp.set(m, comp);
        }
      } else {
        setIsMonolithicFallback(false);
      }

      fitCameraToVisible(instantCamera);
    },
    [fitCameraToVisible],
  );

  useEffect(() => {
    const container = containerRef.current;
    if (!container || !webglOk) return;

    const width = container.clientWidth || 720;
    const height = container.clientHeight || 500;

    const scene = new THREE.Scene();
    scene.background = new THREE.Color('#080a0e');

    const camera = new THREE.PerspectiveCamera(42, width / height, 0.01, 100);
    camera.position.set(1.5, 0.8, 2.2);

    const renderer = new THREE.WebGLRenderer({ antialias: true, powerPreference: 'high-performance' });
    renderer.setSize(width, height);
    renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
    renderer.toneMapping = THREE.ACESFilmicToneMapping;
    renderer.toneMappingExposure = 1.06;
    renderer.outputColorSpace = THREE.SRGBColorSpace;
    renderer.domElement.style.display = 'block';

    const pmrem = new THREE.PMREMGenerator(renderer);
    const envTex = pmrem.fromScene(new RoomEnvironment(), 0.04).texture;
    scene.environment = envTex;

    container.innerHTML = '';
    container.appendChild(renderer.domElement);

    const controls = new OrbitControls(camera, renderer.domElement);
    controls.enableDamping = true;
    controls.dampingFactor = 0.07;
    controls.autoRotateSpeed = 1.4;

    const ambient = new THREE.AmbientLight('#ffffff', 0.36);
    scene.add(ambient);

    const keyLight = new THREE.DirectionalLight('#fff7ed', 2.05);
    keyLight.position.set(4, 6, 4);
    scene.add(keyLight);

    const fillLight = new THREE.DirectionalLight('#cbd5e1', 0.8);
    fillLight.position.set(-3, 2, 4);
    scene.add(fillLight);

    const rimLight = new THREE.DirectionalLight('#22d3ee', 1.05);
    rimLight.position.set(-4, 3, -4);
    scene.add(rimLight);

    const grid = new THREE.GridHelper(6, 20, '#1e2736', '#10151e');
    grid.position.y = -0.65;
    scene.add(grid);

    threeRef.current = {
      scene,
      camera,
      renderer,
      controls,
      modelRoot: null,
      hotspotGroup: null,
      nodeMap: new Map(),
      meshToComp: new Map(),
      compById: new Map(),
      parentShellMeshes: new Set(),
      cameraGoal: null,
      explodeMixer: null,
      explodeAction: null,
      explodeDuration: 0,
    };

    const raycaster = new THREE.Raycaster();
    const pointer = new THREE.Vector2();
    let downPos = { x: 0, y: 0 };

    const pickComponentAtEvent = (e: PointerEvent | MouseEvent): ComposantVue | null => {
      const ctx = threeRef.current;
      if (!ctx) return null;
      const rect = renderer.domElement.getBoundingClientRect();
      pointer.x = ((e.clientX - rect.left) / rect.width) * 2 - 1;
      pointer.y = -((e.clientY - rect.top) / rect.height) * 2 + 1;
      raycaster.setFromCamera(pointer, camera);

      const candidates = [...ctx.meshToComp.keys()].filter((m) => m.visible);
      if (candidates.length === 0) return null;
      const hits = raycaster.intersectObjects(candidates, false);
      if (hits.length === 0) return null;
      return ctx.meshToComp.get(hits[0].object) ?? null;
    };

    const handlePointerDown = (e: PointerEvent) => {
      downPos = { x: e.clientX, y: e.clientY };
      if (threeRef.current) {
        threeRef.current.cameraGoal = null;
      }
    };

    const handlePointerMove = (e: PointerEvent) => {
      const comp = pickComponentAtEvent(e);
      const rect = renderer.domElement.getBoundingClientRect();
      if (comp) {
        renderer.domElement.style.cursor = 'pointer';
        callbacksRef.current.onHoverComponent(comp.identifiant);
        setTooltip({
          x: e.clientX - rect.left,
          y: e.clientY - rect.top,
          comp,
        });
      } else {
        renderer.domElement.style.cursor = 'grab';
        callbacksRef.current.onHoverComponent(null);
        setTooltip(null);
      }
    };

    const handlePointerLeave = () => {
      renderer.domElement.style.cursor = 'grab';
      callbacksRef.current.onHoverComponent(null);
      setTooltip(null);
    };

    const handlePointerUp = (e: PointerEvent) => {
      const dist = Math.hypot(e.clientX - downPos.x, e.clientY - downPos.y);
      if (dist > 5) return;
      const comp = pickComponentAtEvent(e);
      if (comp) {
        callbacksRef.current.onSelectComponent(comp);
      }
    };

    const handleDblClick = (e: MouseEvent) => {
      const comp = pickComponentAtEvent(e);
      if (comp) {
        callbacksRef.current.onIsolateComponent(comp);
      }
    };

    renderer.domElement.addEventListener('pointerdown', handlePointerDown);
    renderer.domElement.addEventListener('pointermove', handlePointerMove);
    renderer.domElement.addEventListener('pointerleave', handlePointerLeave);
    renderer.domElement.addEventListener('pointerup', handlePointerUp);
    renderer.domElement.addEventListener('dblclick', handleDblClick);

    const handleResize = () => {
      if (!container) return;
      const w = container.clientWidth || 720;
      const h = container.clientHeight || 500;
      camera.aspect = w / h;
      camera.updateProjectionMatrix();
      renderer.setSize(w, h);
    };
    const resizeObs = new ResizeObserver(handleResize);
    resizeObs.observe(container);
    window.addEventListener('resize', handleResize);

    let frameId = 0;
    const tempVec = new THREE.Vector3();

    const animate = () => {
      frameId = requestAnimationFrame(animate);
      const ctx = threeRef.current;
      const st = stateRef.current;
      const reduced = prefersReducedMotion();

      controls.autoRotate = st.autoRotate && !reduced;
      controls.update();

      if (ctx) {
        if (ctx.cameraGoal) {
          camera.position.lerp(ctx.cameraGoal.pos, reduced ? 1 : 0.12);
          controls.target.lerp(ctx.cameraGoal.target, reduced ? 1 : 0.12);
          if (camera.position.distanceTo(ctx.cameraGoal.pos) < 0.005) {
            ctx.cameraGoal = null;
          }
        }

        if (ctx.explodeMixer && ctx.explodeAction && !st.isolatedComp) {
          ctx.explodeAction.time = Math.min(
            ctx.explodeDuration,
            Math.max(0, st.explodeFactor * ctx.explodeDuration),
          );
          ctx.explodeMixer.update(0);
        } else {
          for (const comp of st.activeLevelItems) {
            const node = ctx.nodeMap.get(comp.identifiant);
            if (node && node.userData.origPos) {
              const orig = node.userData.origPos as THREE.Vector3;
              tempVec.set(
                orig.x + comp.eclatementX * st.explodeFactor,
                orig.y + comp.eclatementY * st.explodeFactor,
                orig.z + comp.eclatementZ * st.explodeFactor,
              );
              if (reduced) {
                node.position.copy(tempVec);
              } else {
                node.position.lerp(tempVec, 0.16);
              }
            }
          }
        }

        const updateMeshStyle = (
          mesh: THREE.Mesh,
          comp: ComposantVue | undefined,
          isParentShell: boolean,
        ) => {
          const mats = Array.isArray(mesh.material) ? mesh.material : [mesh.material];
          const isSelected = Boolean(comp && comp.identifiant === st.selectedId);
          const isHovered = Boolean(comp && comp.identifiant === st.hoveredId);

          for (const m of mats) {
            const std = m as THREE.MeshStandardMaterial;
            std.wireframe = st.wireframe;

            if (isParentShell && st.transparentParent) {
              std.transparent = true;
              std.opacity = 0.24;
              std.depthWrite = false;
            } else {
              std.transparent = Boolean(std.userData.origTransparent);
              std.opacity = Number(std.userData.origOpacity ?? 1);
              std.depthWrite = std.userData.origDepthWrite !== false;
            }

            if (std.emissive) {
              if (isSelected) {
                std.emissive.copy(AMBER_SELECTED);
                std.emissiveIntensity = 0.6;
              } else if (isHovered) {
                std.emissive.copy(CYAN_HIGHLIGHT);
                std.emissiveIntensity = 0.55;
              } else {
                std.emissive.copy((std.userData.origEmissive as THREE.Color) ?? BLACK_COLOR);
                std.emissiveIntensity = Number(std.userData.origEmissiveIntensity ?? 0);
              }
            }
          }
        };

        for (const [obj, comp] of ctx.meshToComp.entries()) {
          updateMeshStyle(obj as THREE.Mesh, comp, false);
        }
        for (const shellMesh of ctx.parentShellMeshes) {
          updateMeshStyle(shellMesh as THREE.Mesh, undefined, true);
        }
      }

      renderer.render(scene, camera);
    };
    animate();

    return () => {
      cancelAnimationFrame(frameId);
      resizeObs.disconnect();
      window.removeEventListener('resize', handleResize);
      renderer.domElement.removeEventListener('pointerdown', handlePointerDown);
      renderer.domElement.removeEventListener('pointermove', handlePointerMove);
      renderer.domElement.removeEventListener('pointerleave', handlePointerLeave);
      renderer.domElement.removeEventListener('pointerup', handlePointerUp);
      renderer.domElement.removeEventListener('dblclick', handleDblClick);
      controls.dispose();
      envTex.dispose();
      pmrem.dispose();
      renderer.dispose();
      threeRef.current = null;
    };
  }, [webglOk]);

  useEffect(() => {
    const ctx = threeRef.current;
    if (!ctx || !webglOk) return;

    let cancelled = false;
    setStatus('loading');
    setTooltip(null);

    if (ctx.modelRoot) {
      ctx.scene.remove(ctx.modelRoot);
      ctx.modelRoot = null;
    }
    if (ctx.hotspotGroup) {
      ctx.scene.remove(ctx.hotspotGroup);
      ctx.hotspotGroup = null;
    }
    if (ctx.explodeMixer) {
      ctx.explodeMixer.stopAllAction();
      ctx.explodeMixer = null;
      ctx.explodeAction = null;
      ctx.explodeDuration = 0;
    }
    setHasBlenderExplodeAnim(false);

    const onLoaded = (loadedObj: THREE.Object3D, animations: THREE.AnimationClip[] = []) => {
      if (cancelled || !threeRef.current) return;
      const scale = arme.scene3D.echelle > 0 ? arme.scene3D.echelle : 1.0;
      loadedObj.scale.set(scale, scale, scale);
      loadedObj.position.set(
        arme.scene3D.posX || 0,
        arme.scene3D.posY || 0,
        arme.scene3D.posZ || 0,
      );
      cloneMaterialsOnScene(loadedObj);
      saveOriginalPositions(loadedObj);

      const explodeClip = animations.find((clip) => /explode|eclat/i.test(clip.name));
      if (explodeClip && explodeClip.duration > 0) {
        const mixer = new THREE.AnimationMixer(loadedObj);
        const action = mixer.clipAction(explodeClip);
        action.play();
        action.paused = true;
        action.time = 0;
        mixer.update(0);
        threeRef.current.explodeMixer = mixer;
        threeRef.current.explodeAction = action;
        threeRef.current.explodeDuration = explodeClip.duration;
        setHasBlenderExplodeAnim(true);
      }

      threeRef.current.modelRoot = loadedObj;
      threeRef.current.scene.add(loadedObj);
      setStatus('loaded');
      syncHierarchyAndVisibility(true);
    };

    if (activeFormat === 'OBJ') {
      const objLoader = new OBJLoader();
      objLoader.load(
        activeModelUrl,
        (obj) => onLoaded(obj, []),
        undefined,
        () => {
          if (!cancelled) setStatus('error');
        },
      );
    } else {
      const draco = new DRACOLoader();
      draco.setDecoderPath('/draco/');
      const gltfLoader = new GLTFLoader();
      gltfLoader.setDRACOLoader(draco);
      gltfLoader.load(
        activeModelUrl,
        (gltf) => {
          draco.dispose();
          onLoaded(gltf.scene, gltf.animations ?? []);
        },
        undefined,
        () => {
          draco.dispose();
          if (!cancelled) setStatus('error');
        },
      );
    }

    return () => {
      cancelled = true;
    };
  }, [
    activeModelUrl,
    activeFormat,
    arme.identifiant,
    arme.scene3D.echelle,
    arme.scene3D.posX,
    arme.scene3D.posY,
    arme.scene3D.posZ,
    webglOk,
    syncHierarchyAndVisibility,
  ]);

  useEffect(() => {
    setExplodeFactor(0);
    syncHierarchyAndVisibility(false);
  }, [inspectionStack, syncHierarchyAndVisibility]);

  useEffect(() => {
    const onFullscreenChange = () => {
      const active = document.fullscreenElement === wrapperRef.current;
      setIsFullscreen(active);
      if (active) {
        setFsHudSpecOpen(true);
      }
      requestAnimationFrame(() => {
        const container = containerRef.current;
        const ctx = threeRef.current;
        if (container && ctx) {
          const w = container.clientWidth || window.innerWidth;
          const h = container.clientHeight || window.innerHeight;
          ctx.camera.aspect = w / h;
          ctx.camera.updateProjectionMatrix();
          ctx.renderer.setSize(w, h);
          fitCameraToVisible(false);
        }
      });
    };
    document.addEventListener('fullscreenchange', onFullscreenChange);
    return () => document.removeEventListener('fullscreenchange', onFullscreenChange);
  }, [fitCameraToVisible]);

  const handleToolbarKeyDown = (e: KeyboardEvent<HTMLDivElement>) => {
    if (typeof HTMLElement !== 'undefined' && 'focusGroup' in HTMLElement.prototype) return;
    if (e.target instanceof HTMLInputElement && e.target.type === 'range') return;
    const bar = toolbarRef.current;
    if (!bar) return;
    const controls = Array.from(bar.querySelectorAll<HTMLElement>('button:not([disabled]), input'));
    const idx = controls.indexOf(document.activeElement as HTMLElement);
    if (idx === -1) return;

    let nextIdx = -1;
    if (e.key === 'ArrowRight') nextIdx = (idx + 1) % controls.length;
    else if (e.key === 'ArrowLeft') nextIdx = (idx - 1 + controls.length) % controls.length;
    else if (e.key === 'Home') nextIdx = 0;
    else if (e.key === 'End') nextIdx = controls.length - 1;

    if (nextIdx !== -1) {
      e.preventDefault();
      controls[nextIdx]?.focus();
    }
  };

  const toggleFullscreen = () => {
    const el = wrapperRef.current;
    if (!el) return;
    if (!document.fullscreenElement) {
      el.requestFullscreen?.().catch(() => {});
    } else {
      document.exitFullscreen?.().catch(() => {});
    }
  };

  const showFloatingFiche = isFullscreen || showFloatingSpecCard;

  if (!webglOk) {
    return (
      <div className="flex h-full min-h-[22rem] flex-col items-center justify-center bg-[#080a0e] p-6 text-center">
        <Box className="mx-auto mb-3 h-10 w-10 text-amber-400" aria-hidden="true" />
        <h2 className="text-base font-semibold text-[#f3f5f8]">
          Mode de secours 2D (WebGL indisponible)
        </h2>
        <p className="mt-1 text-sm text-[#c5cdd8]">
          L&apos;arborescence des composants et les fiches techniques restent actives.
        </p>
      </div>
    );
  }

  return (
    <div
      ref={wrapperRef}
      className={`relative flex flex-col overflow-hidden bg-[#080a0e] ${
        isFullscreen ? 'h-screen w-screen' : 'h-full min-h-[26rem] w-full'
      }`}
    >
      {/* Zone de rendu WebGL pleine surface (full-bleed) */}
      <div
        id={sceneId}
        ref={containerRef}
        role="img"
        aria-label={`Modèle 3D interactif : ${arme.titre}`}
        className="h-full w-full flex-1"
      />

      {/* Zone sensible latérale gauche pour déclencher le cadre d'arborescence au survol du bord */}
      <div
        aria-hidden="true"
        onMouseEnter={openTreeOnHover}
        onMouseLeave={scheduleTreeClose}
        className=" absolute inset-y-14 left-0 z-20 w-2.5"
      />

      {/* HUD supérieur : Bouton/Cadre d'arborescence en survol + Fil d'Ariane 3D + Métadonnées scène */}
      <div className="pointer-events-none absolute inset-x-3 top-3 z-30 flex flex-wrap items-start justify-between gap-2">
        <div className="flex flex-wrap items-center gap-2">
          {/* Déclencheur & zone de maintien au survol de l'arborescence flottante */}
          <div
            data-testid="floating-tree-zone"
            onMouseEnter={openTreeOnHover}
            onMouseLeave={scheduleTreeClose}
            className="pointer-events-auto relative"
          >
            <button
              type="button"
              data-testid="floating-tree-trigger"
              aria-expanded={isTreeOpen}
              aria-controls={floatingTreeId}
              onFocus={openTreeOnHover}
              onClick={() => {
                setTreePinned((prev) => {
                  const next = !prev;
                  if (next) setTreeHovered(true);
                  return next;
                });
              }}
              title="Survoler pour ouvrir l’arborescence • Cliquer pour épingler"
              className={`inline-flex min-h-[2.125rem] items-center gap-1.5 rounded-lg border px-2.5 py-1 text-xs font-semibold shadow-lg backdrop-blur-md transition ${
                isTreeOpen
                  ? 'border-cyan-400 bg-[#12161d]/95 text-cyan-200'
                  : 'border-[#3e4c63] bg-[#12161d]/85 text-[#f3f5f8] hover:border-cyan-400/70 hover:text-cyan-200'
              }`}
            >
              <Layers className="h-3.5 w-3.5 text-cyan-400" aria-hidden="true" />
              <span>Arborescence</span>
              <span className="rounded bg-[#191f29] px-1.5 py-0 font-mono text-xs text-cyan-300 tabular-nums">
                {arme.nbComposants}
              </span>
              {treePinned && <Pin className="h-3 w-3 text-cyan-300" aria-hidden="true" />}
            </button>
          </div>

          {/* Fil d'Ariane hiérarchique 3D */}
          <nav
            aria-label="Hiérarchie 3D"
            className="pointer-events-auto flex flex-wrap items-center gap-1 rounded-lg border border-[#3e4c63]/80 bg-[#12161d]/85 px-2 py-1 text-xs shadow-lg backdrop-blur-md"
          >
            <button
              type="button"
              aria-current={inspectionStack.length === 0 ? 'page' : undefined}
              onClick={() => onBreadcrumbNavigate(-1)}
              className={`inline-flex min-h-[1.625rem] items-center gap-1.5 rounded-md px-2 py-0.5 font-medium transition ${
                inspectionStack.length === 0
                  ? 'bg-cyan-500/20 text-cyan-200'
                  : 'text-[#c5cdd8] hover:bg-[#191f29] hover:text-white'
              }`}
            >
              <Box className="h-3.5 w-3.5 text-cyan-400" aria-hidden="true" />
              <span>{arme.titre}</span>
            </button>

            {inspectionStack.map((item, idx) => {
              const isLast = idx === inspectionStack.length - 1;
              return (
                <span key={item.identifiant} className="inline-flex items-center gap-1">
                  <ChevronRight className="h-3.5 w-3.5 text-[#9aa5b5]" aria-hidden="true" />
                  <button
                    type="button"
                    aria-current={isLast ? 'page' : undefined}
                    onClick={() => onBreadcrumbNavigate(idx)}
                    className={`min-h-[1.625rem] rounded-md px-2 py-0.5 font-medium transition ${
                      isLast
                        ? 'bg-amber-500/20 text-amber-200'
                        : 'text-[#c5cdd8] hover:bg-[#191f29] hover:text-white'
                    }`}
                  >
                    {item.nom}
                  </button>
                </span>
              );
            })}

            {inspectionStack.length > 0 && (
              <button
                type="button"
                onClick={() => onBreadcrumbNavigate(inspectionStack.length - 2)}
                aria-label="Remonter au niveau parent"
                title="Remonter au niveau parent"
                className="ml-1 inline-flex min-h-[1.625rem] items-center gap-1 rounded-md border border-[#3e4c63] bg-[#191f29] px-2 py-0.5 text-xs font-medium text-[#f3f5f8] transition hover:border-cyan-400/60"
              >
                <ArrowLeft className="h-3 w-3" aria-hidden="true" />
                <span>Parent</span>
              </button>
            )}
          </nav>
        </div>

        {/* Badges techniques à droite + bouton mini-fiche en plein écran */}
        <div className="pointer-events-auto flex items-center gap-1.5">
          {showFloatingFiche && !fsHudSpecOpen && (
            <button
              type="button"
              onClick={() => setFsHudSpecOpen(true)}
              className="inline-flex min-h-[2rem] items-center gap-1.5 rounded-lg border border-[#3e4c63] bg-[#12161d]/85 px-2.5 py-1 text-xs font-medium text-[#f3f5f8] shadow-lg backdrop-blur-md transition hover:border-cyan-400/70"
            >
              <FileText className="h-3.5 w-3.5 text-cyan-400" aria-hidden="true" />
              <span>Fiche</span>
            </button>
          )}
          <span className="rounded-lg border border-[#283140] bg-[#12161d]/85 px-2.5 py-1 font-mono text-xs text-[#c5cdd8] shadow-lg backdrop-blur-md tabular-nums">
            {activeFormat} • {activeLevelItems.length} pièce{activeLevelItems.length > 1 ? 's' : ''}
            {hasBlenderExplodeAnim && !isolatedComp && ' • NLA'}
          </span>
        </div>
      </div>

      {/* CADRE D'ARBORESCENCE FLOTTANT EN SURVOL (actif en mode normal ET en plein écran) */}
      {isTreeOpen && (
        <div
          id={floatingTreeId}
          data-testid="floating-tree-panel"
          onMouseEnter={openTreeOnHover}
          onMouseLeave={scheduleTreeClose}
          onKeyDown={(e) => {
            if (e.key === 'Escape' && !treePinned) {
              e.stopPropagation();
              setTreeHovered(false);
            }
          }}
          className="pointer-events-auto absolute bottom-16 left-3 top-14 z-30 flex w-[19.5rem] max-w-[calc(100%-1.5rem)] flex-col overflow-hidden rounded-lg border border-[#3e4c63] bg-[#12161d]/92 shadow-2xl backdrop-blur-md sm:w-[22rem]"
        >
          <ComponentTree
            variant="overlay"
            composants={arme.fichesComposants}
            totalCount={arme.nbComposants}
            selectedId={selectedId}
            hoveredId={hoveredId}
            isolatedId={isolatedComp?.identifiant ?? null}
            onSelect={onSelectComponent}
            onHover={onHoverComponent}
            onIsolate={onIsolateComponent}
            pinned={treePinned}
            onTogglePin={() => setTreePinned((v) => !v)}
            onCloseOverlay={() => {
              setTreePinned(false);
              setTreeHovered(false);
            }}
          />
        </div>
      )}

      {/* MINI-FICHE TECHNIQUE HUD EN PLEIN ÉCRAN (ou lorsque l'inspecteur droit est masqué) */}
      {showFloatingFiche && fsHudSpecOpen && (
        <aside
          aria-label="Synthèse technique en surimpression"
          className="pointer-events-auto absolute right-3 top-14 z-20 hidden w-72 flex-col gap-2.5 rounded-lg border border-[#3e4c63] bg-[#12161d]/90 p-3.5 text-xs shadow-2xl backdrop-blur-md md:flex"
        >
          <div className="flex items-start justify-between gap-2 border-b border-[#283140] pb-2">
            <div className="min-w-0">
              <span className="text-xs font-semibold text-cyan-300">
                {activeHudComp ? `Composant • N${activeHudComp.niveauProfondeur}` : arme.nomCategorie}
              </span>
              <h3 className="mt-0.5 text-sm font-bold text-[#f3f5f8]">
                {activeHudComp ? activeHudComp.nom : arme.titre}
              </h3>
            </div>
            <button
              type="button"
              onClick={() => setFsHudSpecOpen(false)}
              aria-label="Masquer la synthèse technique"
              className="inline-flex min-h-[1.625rem] min-w-[1.625rem] items-center justify-center rounded-md text-[#c5cdd8] hover:bg-[#191f29] hover:text-white"
            >
              <X className="h-3.5 w-3.5" aria-hidden="true" />
            </button>
          </div>

          {activeHudComp ? (
            <>
              <dl className="grid grid-cols-2 gap-2 tabular-nums">
                <div>
                  <dt className="text-[#9aa5b5]">Matériau</dt>
                  <dd className="font-semibold text-[#f3f5f8]">{activeHudComp.materiau}</dd>
                </div>
                <div>
                  <dt className="text-[#9aa5b5]">Masse</dt>
                  <dd className="font-semibold text-amber-300">{activeHudComp.poidsGrammes} g</dd>
                </div>
              </dl>
              {activeHudComp.fonctionTechnique && (
                <p className="text-[#c5cdd8]">{activeHudComp.fonctionTechnique}</p>
              )}
              <div className="flex items-center gap-1.5 pt-1">
                {isolatedComp?.identifiant !== activeHudComp.identifiant && (
                  <button
                    type="button"
                    onClick={() => onIsolateComponent(activeHudComp)}
                    className="inline-flex min-h-[1.875rem] flex-1 items-center justify-center gap-1 rounded-md bg-cyan-600 px-2.5 py-1 font-semibold text-white hover:bg-cyan-500"
                  >
                    <Crosshair className="h-3.5 w-3.5" aria-hidden="true" />
                    <span>Isoler</span>
                  </button>
                )}
                <button
                  type="button"
                  onClick={() => onBreadcrumbNavigate(-1)}
                  className="inline-flex min-h-[1.875rem] items-center justify-center gap-1 rounded-md border border-[#3e4c63] bg-[#191f29] px-2.5 py-1 font-medium text-[#f3f5f8] hover:border-cyan-400/60"
                >
                  <ArrowLeft className="h-3 w-3" aria-hidden="true" />
                  <span>Arme</span>
                </button>
              </div>
            </>
          ) : (
            <dl className="grid grid-cols-2 gap-2 tabular-nums">
              <div>
                <dt className="text-[#9aa5b5]">Calibre</dt>
                <dd className="font-semibold text-[#f3f5f8]">{arme.calibre}</dd>
              </div>
              <div>
                <dt className="text-[#9aa5b5]">Masse</dt>
                <dd className="font-semibold text-cyan-300">{arme.poidsTotalGrammes} g</dd>
              </div>
              <div>
                <dt className="text-[#9aa5b5]">Origine</dt>
                <dd className="font-semibold text-[#f3f5f8]">{arme.paysOrigine}</dd>
              </div>
              <div>
                <dt className="text-[#9aa5b5]">Portée</dt>
                <dd className="font-semibold text-[#f3f5f8]">
                  {arme.porteeEfficaceM ? `${arme.porteeEfficaceM} m` : 'N/C'}
                </dd>
              </div>
            </dl>
          )}
        </aside>
      )}

      {/* États de chargement / erreur */}
      {status === 'loading' && (
        <div className="pointer-events-none absolute inset-0 z-10 flex items-center justify-center bg-[#080a0e]/75 backdrop-blur-sm">
          <div className="flex items-center gap-2.5 rounded-lg border border-[#3e4c63] bg-[#12161d] px-4 py-2.5 text-sm text-cyan-200">
            <Sparkles className="h-4 w-4 animate-spin" aria-hidden="true" />
            Chargement de la géométrie 3D...
          </div>
        </div>
      )}

      {status === 'error' && (
        <div
          role="alert"
          className="absolute inset-0 z-10 flex items-center justify-center bg-[#080a0e]/85 p-4 text-center"
        >
          <div className="max-w-sm rounded-lg border border-rose-400/50 bg-[#12161d] p-4 text-sm text-rose-200">
            Échec du chargement de <code>{activeModelUrl}</code>.
          </div>
        </div>
      )}

      {/* Infobulle contextuelle au survol direct d'un maillage 3D */}
      {tooltip && (
        <div
          className="pointer-events-none absolute z-20 max-w-xs rounded-lg border border-cyan-400/55 bg-[#12161d]/95 px-3 py-2 text-xs shadow-2xl backdrop-blur"
          style={{
            left: Math.min(tooltip.x + 14, (containerRef.current?.clientWidth || 400) - 220),
            top: Math.max(tooltip.y - 12, 52),
          }}
        >
          <div className="font-semibold text-cyan-200">{tooltip.comp.nom}</div>
          <div className="mt-0.5 text-[#c5cdd8] tabular-nums">
            {tooltip.comp.materiau} • {tooltip.comp.poidsGrammes} g
          </div>
          {tooltip.comp.sousPieces.length > 0 && (
            <div className="mt-1 text-xs text-amber-300 tabular-nums">
              {tooltip.comp.sousPieces.length} sous-composant
              {tooltip.comp.sousPieces.length > 1 ? 's' : ''}
            </div>
          )}
        </div>
      )}

      {isMonolithicFallback && (
        <div className="pointer-events-none absolute bottom-16 left-3 z-20 rounded-md border border-[#3e4c63] bg-[#12161d]/90 px-2.5 py-1 text-xs text-amber-200">
          Repères 3D actifs (maillage monolithique)
        </div>
      )}

      {/* Barre d'outils 3D flottante en bas de scène (role="toolbar") */}
      <div className="pointer-events-none absolute inset-x-3 bottom-3 z-20 flex justify-center">
        <div
          ref={toolbarRef}
          role="toolbar"
          aria-label="Contrôles de la scène 3D"
          aria-controls={sceneId}
          onKeyDown={handleToolbarKeyDown}
          className="pointer-events-auto flex max-w-full flex-wrap items-center justify-between gap-3 rounded-lg border border-[#3e4c63]/85 bg-[#12161d]/90 px-3 py-2 shadow-2xl backdrop-blur-md"
          {...({ focusgroup: 'toolbar wrap' } as Record<string, string>)}
        >
          <div role="group" aria-label="Éclatement mécanique" className="flex flex-wrap items-center gap-2.5">
            <button
              type="button"
              aria-pressed={explodeFactor > 0.05}
              onClick={() => setExplodeFactor((v) => (v > 0.05 ? 0 : 0.75))}
              className={`inline-flex min-h-[2rem] items-center gap-1.5 rounded-lg border px-2.5 py-1 text-xs font-medium transition ${
                explodeFactor > 0.05
                  ? 'border-amber-400 bg-amber-500/20 text-amber-200'
                  : 'border-[#3e4c63] bg-[#191f29] text-[#f3f5f8] hover:border-amber-400/50'
              }`}
            >
              <Layers className="h-3.5 w-3.5" aria-hidden="true" />
              <span>Vue éclatée</span>
            </button>

            <div className="flex items-center gap-2">
              <input
                type="range"
                min={0}
                max={1}
                step={0.01}
                value={explodeFactor}
                onChange={(e) => setExplodeFactor(parseFloat(e.target.value))}
                aria-label="Amplitude de la vue éclatée"
                className="h-2 w-24 cursor-pointer accent-amber-400 sm:w-32"
              />
              <span className="w-10 font-mono text-xs text-[#c5cdd8] tabular-nums">
                {Math.round(explodeFactor * 100)}%
              </span>
            </div>

            {isolatedComp && isolatedComp.sousPieces.length > 0 && (
              <button
                type="button"
                aria-pressed={transparentParent}
                onClick={() => setTransparentParent((v) => !v)}
                title="Transparence de l'enveloppe parente"
                className={`inline-flex min-h-[2rem] items-center gap-1.5 rounded-lg border px-2.5 py-1 text-xs font-medium transition ${
                  transparentParent
                    ? 'border-cyan-400 bg-cyan-500/20 text-cyan-200'
                    : 'border-[#3e4c63] bg-[#191f29] text-[#c5cdd8]'
                }`}
              >
                <Eye className="h-3.5 w-3.5" aria-hidden="true" />
                <span>Rayon-X</span>
              </button>
            )}
          </div>

          <div role="group" aria-label="Affichage et caméra" className="flex flex-wrap items-center gap-1.5">
            <button
              type="button"
              aria-pressed={autoRotate}
              aria-label="Rotation automatique"
              title="Rotation automatique"
              onClick={() => setAutoRotate((v) => !v)}
              className={`inline-flex min-h-[2rem] min-w-[2rem] items-center justify-center rounded-lg border px-2 py-1 text-xs transition ${
                autoRotate
                  ? 'border-cyan-400 bg-cyan-500/20 text-cyan-200'
                  : 'border-[#3e4c63] bg-[#191f29] text-[#c5cdd8] hover:text-white'
              }`}
            >
              <RotateCw className="h-3.5 w-3.5" aria-hidden="true" />
            </button>

            <button
              type="button"
              aria-pressed={wireframe}
              aria-label="Affichage filaire"
              title="Affichage filaire"
              onClick={() => setWireframe((v) => !v)}
              className={`inline-flex min-h-[2rem] min-w-[2rem] items-center justify-center rounded-lg border px-2 py-1 text-xs transition ${
                wireframe
                  ? 'border-cyan-400 bg-cyan-500/20 text-cyan-200'
                  : 'border-[#3e4c63] bg-[#191f29] text-[#c5cdd8] hover:text-white'
              }`}
            >
              <Grid3x3 className="h-3.5 w-3.5" aria-hidden="true" />
            </button>

            <span
              role="separator"
              aria-orientation="vertical"
              className="mx-0.5 h-5 border-l border-[#3e4c63]"
            />

            <button
              type="button"
              onClick={() => fitCameraToVisible(false)}
              aria-label="Recentrer la caméra"
              title="Recentrer la caméra"
              className="inline-flex min-h-[2rem] min-w-[2rem] items-center justify-center rounded-lg border border-[#3e4c63] bg-[#191f29] px-2 py-1 text-xs text-[#c5cdd8] transition hover:text-white"
            >
              <Focus className="h-3.5 w-3.5" aria-hidden="true" />
            </button>

            {inspectionStack.length > 0 && (
              <button
                type="button"
                onClick={() => onBreadcrumbNavigate(-1)}
                aria-label="Revenir à l'arme entière"
                title="Revenir à l'arme entière"
                className="inline-flex min-h-[2rem] items-center gap-1 rounded-lg border border-[#3e4c63] bg-[#191f29] px-2.5 py-1 text-xs font-medium text-[#f3f5f8] transition hover:border-cyan-400/60"
              >
                <RotateCcw className="h-3.5 w-3.5" aria-hidden="true" />
                <span>Arme entière</span>
              </button>
            )}

            <button
              type="button"
              aria-pressed={isFullscreen}
              onClick={toggleFullscreen}
              aria-label={isFullscreen ? 'Quitter le plein écran' : 'Plein écran'}
              title={isFullscreen ? 'Quitter le plein écran' : 'Plein écran'}
              className="inline-flex min-h-[2rem] min-w-[2rem] items-center justify-center rounded-lg border border-[#3e4c63] bg-[#191f29] px-2 py-1 text-xs text-[#c5cdd8] transition hover:text-white"
            >
              {isFullscreen ? (
                <Minimize2 className="h-3.5 w-3.5" aria-hidden="true" />
              ) : (
                <Maximize2 className="h-3.5 w-3.5" aria-hidden="true" />
              )}
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
