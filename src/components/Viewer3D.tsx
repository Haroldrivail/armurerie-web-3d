import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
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
  Eye,
  Focus,
  Layers,
  Maximize2,
  Minimize2,
  RotateCcw,
  RotateCw,
  Sparkles,
} from 'lucide-react';
import type { ComposantVue, PageDetailArme } from '../types/armurerie';
import { findObjectByBlenderName } from '../utils/blenderNodeMatcher';

interface Viewer3DProps {
  arme: PageDetailArme;
  selectedId: string | null;
  hoveredId: string | null;
  inspectionStack: ComposantVue[];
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

const CYAN_HIGHLIGHT = new THREE.Color('#06b6d4');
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
  hoveredId,
  inspectionStack,
  onSelectComponent,
  onHoverComponent,
  onIsolateComponent,
  onBreadcrumbNavigate,
}: Viewer3DProps) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const wrapperRef = useRef<HTMLDivElement | null>(null);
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

  const isolatedComp = inspectionStack.length > 0 ? inspectionStack[inspectionStack.length - 1] : null;
  const activeLevelItems: ComposantVue[] = useMemo(() => {
    if (!isolatedComp) return arme.fichesComposants;
    return isolatedComp.sousPieces.length > 0 ? isolatedComp.sousPieces : [isolatedComp];
  }, [arme.fichesComposants, isolatedComp]);

  // Refs pour accès synchrone dans la boucle rAF et les handlers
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

  // Refs Three.js persistants entre changements de niveau d'isolation sur la même arme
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
    const dist = (maxDim / (2 * Math.tan(fov / 2))) * 1.45;
    const offsetDir = new THREE.Vector3(0.55, 0.35, 1.0).normalize();
    const targetPos = center.clone().add(offsetDir.multiplyScalar(dist));

    ctx.camera.near = Math.max(dist / 200, 0.005);
    ctx.camera.far = Math.max(dist * 30, 50);
    ctx.camera.updateProjectionMatrix();

    if (instant) {
      ctx.camera.position.copy(targetPos);
      ctx.controls.target.copy(center);
      ctx.controls.update();
      ctx.cameraGoal = null;
    } else {
      ctx.cameraGoal = { pos: targetPos, target: center };
    }
  }, []);

  // Recalibrer la visibilité, le mapping interactif et la caméra dès que le niveau d'isolation change
  const syncHierarchyAndVisibility = useCallback(
    (instantCamera = false) => {
      const ctx = threeRef.current;
      if (!ctx || !ctx.modelRoot) return;
      const { activeLevelItems: items, isolatedComp: isolated } = stateRef.current;

      // Réinitialiser les positions d'éclatement pour repartir proprement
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

      // Déterminer le sous-arbre racine visible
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

      // Visibilité : tout cacher puis afficher uniquement le sous-arbre actif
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

      // Mapper chaque composant interactif du niveau courant à ses nœuds et maillages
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

      // Identifier les maillages propres à la coque du parent isolé (si sous-pièces présentes)
      if (isolated && isolated.sousPieces.length > 0 && isolatedFoundInModel) {
        activeRoot.traverse((obj) => {
          const m = obj as THREE.Mesh;
          if (m.isMesh && !childSubtreeMeshes.has(m)) {
            ctx.parentShellMeshes.add(m);
          }
        });
      }

      // Fallback hotspots si le modèle GLB est monolithique (nœuds absents)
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

  // Initialisation de la scène WebGL (une fois au montage)
  useEffect(() => {
    const container = containerRef.current;
    if (!container || !webglOk) return;

    const width = container.clientWidth || 720;
    const height = container.clientHeight || 480;

    const scene = new THREE.Scene();
    scene.background = new THREE.Color('#070b14');

    const camera = new THREE.PerspectiveCamera(42, width / height, 0.01, 100);
    camera.position.set(1.5, 0.8, 2.2);

    const renderer = new THREE.WebGLRenderer({ antialias: true, powerPreference: 'high-performance' });
    renderer.setSize(width, height);
    renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
    renderer.toneMapping = THREE.ACESFilmicToneMapping;
    renderer.toneMappingExposure = 1.15;
    renderer.outputColorSpace = THREE.SRGBColorSpace;

    const pmrem = new THREE.PMREMGenerator(renderer);
    const envTex = pmrem.fromScene(new RoomEnvironment(), 0.04).texture;
    scene.environment = envTex;

    container.innerHTML = '';
    container.appendChild(renderer.domElement);

    const controls = new OrbitControls(camera, renderer.domElement);
    controls.enableDamping = true;
    controls.dampingFactor = 0.07;
    controls.autoRotateSpeed = 1.4;

    const ambient = new THREE.AmbientLight('#ffffff', 0.45);
    scene.add(ambient);

    const keyLight = new THREE.DirectionalLight('#ffffff', 1.6);
    keyLight.position.set(4, 6, 4);
    scene.add(keyLight);

    const rimLight = new THREE.DirectionalLight('#38bdf8', 0.85);
    rimLight.position.set(-4, 3, -4);
    scene.add(rimLight);

    const grid = new THREE.GridHelper(6, 20, '#1e293b', '#0f172a');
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
      if (dist > 5) return; // C'était une rotation caméra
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
      const h = container.clientHeight || 480;
      camera.aspect = w / h;
      camera.updateProjectionMatrix();
      renderer.setSize(w, h);
    };
    const resizeObs = new ResizeObserver(handleResize);
    resizeObs.observe(container);

    let frameId = 0;
    const tempVec = new THREE.Vector3();

    const animate = () => {
      frameId = requestAnimationFrame(animate);
      const ctx = threeRef.current;
      const st = stateRef.current;

      controls.autoRotate = st.autoRotate;
      controls.update();

      if (ctx) {
        // Animation fluide de caméra lors d'un recentrage / isolation
        if (ctx.cameraGoal) {
          camera.position.lerp(ctx.cameraGoal.pos, 0.12);
          controls.target.lerp(ctx.cameraGoal.target, 0.12);
          if (camera.position.distanceTo(ctx.cameraGoal.pos) < 0.005) {
            ctx.cameraGoal = null;
          }
        }

        // Animation vue éclatée : priorité à l'animation Blender 'Explode' si présente au niveau arme complète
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
              node.position.lerp(tempVec, 0.16);
            }
          }
        }

        // Mise à jour surbrillance (hover / selected), wireframe & transparence coque parente
        const updateMeshStyle = (mesh: THREE.Mesh, comp: ComposantVue | undefined, isParentShell: boolean) => {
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

  // Chargement du modèle 3D lorsque l'arme ou un urlModeleSpecifique change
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
      loadedObj.position.set(arme.scene3D.posX || 0, arme.scene3D.posY || 0, arme.scene3D.posZ || 0);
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

  // Synchronisation lors du changement de profondeur dans inspectionStack
  useEffect(() => {
    setExplodeFactor(0);
    syncHierarchyAndVisibility(false);
  }, [inspectionStack, syncHierarchyAndVisibility]);

  const toggleFullscreen = () => {
    const el = wrapperRef.current;
    if (!el) return;
    if (!document.fullscreenElement) {
      el.requestFullscreen?.().then(() => setIsFullscreen(true)).catch(() => {});
    } else {
      document.exitFullscreen?.().then(() => setIsFullscreen(false)).catch(() => {});
    }
  };

  if (!webglOk) {
    return (
      <div className="rounded-xl border border-amber-500/40 bg-slate-900/90 p-6 text-center">
        <Box className="mx-auto mb-3 h-10 w-10 text-amber-400" />
        <h3 className="text-base font-semibold text-slate-100">
          Mode de secours 2D (WebGL indisponible sur ce navigateur)
        </h3>
        <p className="mt-1 text-sm text-slate-400">
          L&apos;arborescence interactive des composants et la fiche technique restent pleinement utilisables ci-contre.
        </p>
      </div>
    );
  }

  return (
    <div
      ref={wrapperRef}
      className="relative flex flex-col overflow-hidden rounded-xl border border-slate-800 bg-[#070b14] shadow-xl"
    >
      {/* Barre de navigation hiérarchique (Fil d'Ariane d'isolation récursive) */}
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-800/90 bg-slate-900/90 px-3 py-2">
        <nav className="flex flex-wrap items-center gap-1 text-xs" aria-label="Fil d'Ariane 3D">
          <button
            type="button"
            onClick={() => onBreadcrumbNavigate(-1)}
            className={`inline-flex items-center gap-1 rounded-md px-2 py-1 font-medium transition ${
              inspectionStack.length === 0
                ? 'bg-cyan-500/20 text-cyan-300 ring-1 ring-cyan-500/40'
                : 'text-slate-300 hover:bg-slate-800'
            }`}
          >
            <Box className="h-3.5 w-3.5" />
            {arme.titre}
          </button>

          {inspectionStack.map((item, idx) => {
            const isLast = idx === inspectionStack.length - 1;
            return (
              <span key={item.identifiant} className="inline-flex items-center gap-1">
                <ChevronRight className="h-3.5 w-3.5 text-slate-500" />
                <button
                  type="button"
                  onClick={() => onBreadcrumbNavigate(idx)}
                  className={`rounded-md px-2 py-1 font-medium transition ${
                    isLast
                      ? 'bg-amber-500/20 text-amber-300 ring-1 ring-amber-500/40'
                      : 'text-slate-300 hover:bg-slate-800'
                  }`}
                >
                  {item.nom}
                </button>
              </span>
            );
          })}
        </nav>

        <div className="flex items-center gap-1.5">
          {inspectionStack.length > 0 && (
            <button
              type="button"
              onClick={() => onBreadcrumbNavigate(inspectionStack.length - 2)}
              className="inline-flex items-center gap-1 rounded-md border border-slate-700 bg-slate-800 px-2.5 py-1 text-xs font-medium text-slate-200 hover:border-cyan-500/50 hover:text-cyan-300"
            >
              <ArrowLeft className="h-3.5 w-3.5" />
              Niveau parent
            </button>
          )}
          <span className="rounded bg-slate-800 px-2 py-0.5 text-[11px] font-mono text-slate-400">
            {activeFormat} • {activeLevelItems.length} pièce(s) active(s)
            {hasBlenderExplodeAnim && !isolatedComp && ' • Anim. Blender'}
          </span>
        </div>
      </div>

      {/* Zone de rendu WebGL */}
      <div className="relative h-[420px] w-full sm:h-[470px]">
        <div ref={containerRef} className="h-full w-full" aria-label={`Scène 3D ${arme.titre}`} />

        {status === 'loading' && (
          <div className="pointer-events-none absolute inset-0 flex items-center justify-center bg-slate-950/70 backdrop-blur-sm">
            <div className="flex items-center gap-2.5 rounded-lg border border-slate-700 bg-slate-900 px-4 py-2.5 text-sm text-cyan-300">
              <Sparkles className="h-4 w-4 animate-spin" />
              Chargement du modèle 3D...
            </div>
          </div>
        )}

        {status === 'error' && (
          <div className="absolute inset-0 flex items-center justify-center bg-slate-950/80 p-4 text-center">
            <div className="max-w-sm rounded-lg border border-rose-500/40 bg-slate-900 p-4 text-sm text-rose-200">
              Impossible de charger <code>{activeModelUrl}</code>. Vérifiez sa présence dans{' '}
              <code>public/models/</code>.
            </div>
          </div>
        )}

        {/* Tooltip flottant au survol 3D */}
        {tooltip && (
          <div
            className="pointer-events-none absolute z-20 max-w-xs rounded-lg border border-cyan-500/50 bg-slate-950/95 px-3 py-2 text-xs shadow-2xl backdrop-blur"
            style={{
              left: Math.min(tooltip.x + 14, (containerRef.current?.clientWidth || 400) - 220),
              top: Math.max(tooltip.y - 12, 8),
            }}
          >
            <div className="font-semibold text-cyan-300">{tooltip.comp.nom}</div>
            <div className="mt-0.5 text-slate-300">
              {tooltip.comp.materiau} • {tooltip.comp.poidsGrammes} g
            </div>
            {tooltip.comp.sousPieces.length > 0 && (
              <div className="mt-1 text-[11px] text-amber-300">
                {tooltip.comp.sousPieces.length} sous-composant(s) — Double-clic pour isoler
              </div>
            )}
          </div>
        )}

        {/* Badge guide rapide en bas à gauche */}
        <div className="pointer-events-none absolute bottom-3 left-3 hidden rounded-md border border-slate-800/80 bg-slate-950/80 px-2.5 py-1 text-[11px] text-slate-400 backdrop-blur sm:block">
          Glisser : pivoter • Molette : zoom • Clic : fiche • Double-clic : isoler
          {isMonolithicFallback && ' • Mode hotspots (maillage unique)'}
        </div>
      </div>

      {/* Barre d'outils 3D (Vue éclatée, transparence parent, rotation, filaire, recentrer, plein écran) */}
      <div className="flex flex-wrap items-center justify-between gap-3 border-t border-slate-800 bg-slate-900/95 px-3 py-2.5">
        <div className="flex flex-wrap items-center gap-2.5">
          <button
            type="button"
            onClick={() => setExplodeFactor((v) => (v > 0.05 ? 0 : 0.75))}
            className={`inline-flex items-center gap-1.5 rounded-lg border px-2.5 py-1.5 text-xs font-medium transition ${
              explodeFactor > 0.05
                ? 'border-amber-500/60 bg-amber-500/15 text-amber-300'
                : 'border-slate-700 bg-slate-800 text-slate-200 hover:border-slate-500'
            }`}
          >
            <Layers className="h-3.5 w-3.5" />
            Vue éclatée
          </button>

          <div className="flex items-center gap-2">
            <input
              type="range"
              min={0}
              max={1}
              step={0.01}
              value={explodeFactor}
              onChange={(e) => setExplodeFactor(parseFloat(e.target.value))}
              aria-label="Intensité de la vue éclatée"
              className="h-1.5 w-24 cursor-pointer accent-amber-400 sm:w-32"
            />
            <span className="w-9 font-mono text-[11px] text-slate-400">
              {Math.round(explodeFactor * 100)}%
            </span>
          </div>

          {isolatedComp && isolatedComp.sousPieces.length > 0 && (
            <button
              type="button"
              onClick={() => setTransparentParent((v) => !v)}
              title="Rendre l'enveloppe du composant isolé translucide pour voir ses sous-composants internes"
              className={`inline-flex items-center gap-1.5 rounded-lg border px-2.5 py-1.5 text-xs font-medium transition ${
                transparentParent
                  ? 'border-cyan-500/50 bg-cyan-500/15 text-cyan-300'
                  : 'border-slate-700 bg-slate-800 text-slate-300'
              }`}
            >
              <Eye className="h-3.5 w-3.5" />
              Rayon-X parent
            </button>
          )}
        </div>

        <div className="flex flex-wrap items-center gap-1.5">
          <button
            type="button"
            onClick={() => setAutoRotate((v) => !v)}
            className={`inline-flex items-center gap-1 rounded-lg border px-2.5 py-1.5 text-xs transition ${
              autoRotate
                ? 'border-cyan-500/50 bg-cyan-500/15 text-cyan-300'
                : 'border-slate-700 bg-slate-800 text-slate-300 hover:bg-slate-700'
            }`}
          >
            <RotateCw className="h-3.5 w-3.5" />
            Rotation
          </button>

          <button
            type="button"
            onClick={() => setWireframe((v) => !v)}
            className={`inline-flex items-center gap-1 rounded-lg border px-2.5 py-1.5 text-xs transition ${
              wireframe
                ? 'border-cyan-500/50 bg-cyan-500/15 text-cyan-300'
                : 'border-slate-700 bg-slate-800 text-slate-300 hover:bg-slate-700'
            }`}
          >
            Filaire
          </button>

          <button
            type="button"
            onClick={() => fitCameraToVisible(false)}
            className="inline-flex items-center gap-1 rounded-lg border border-slate-700 bg-slate-800 px-2.5 py-1.5 text-xs text-slate-300 hover:bg-slate-700"
            title="Recentrer la caméra"
          >
            <Focus className="h-3.5 w-3.5" />
            Recentrer
          </button>

          {inspectionStack.length > 0 && (
            <button
              type="button"
              onClick={() => onBreadcrumbNavigate(-1)}
              className="inline-flex items-center gap-1 rounded-lg border border-slate-700 bg-slate-800 px-2.5 py-1.5 text-xs text-slate-300 hover:bg-slate-700"
            >
              <RotateCcw className="h-3.5 w-3.5" />
              Arme entière
            </button>
          )}

          <button
            type="button"
            onClick={toggleFullscreen}
            className="inline-flex items-center rounded-lg border border-slate-700 bg-slate-800 p-1.5 text-slate-300 hover:bg-slate-700"
            title="Plein écran"
          >
            {isFullscreen ? <Minimize2 className="h-3.5 w-3.5" /> : <Maximize2 className="h-3.5 w-3.5" />}
          </button>
        </div>
      </div>
    </div>
  );
}
