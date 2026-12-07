import { useEffect, useRef, useState } from 'react';
import * as THREE from 'three';
import { OrbitControls } from 'three/examples/jsm/controls/OrbitControls.js';
import { GLTFLoader } from 'three/examples/jsm/loaders/GLTFLoader.js';
import { OBJLoader } from 'three/examples/jsm/loaders/OBJLoader.js';

function createFallbackMesh() {
  const group = new THREE.Group();
  const metalMat = new THREE.MeshStandardMaterial({ color: 0x2c3e50, metalness: 0.75, roughness: 0.35 });
  const polymerMat = new THREE.MeshStandardMaterial({ color: 0x1a1d24, metalness: 0.15, roughness: 0.75 });
  const accentMat = new THREE.MeshStandardMaterial({ color: 0xd97706, metalness: 0.6, roughness: 0.4 });

  const slide = new THREE.Mesh(new THREE.BoxGeometry(2.2, 0.38, 0.34), metalMat);
  slide.position.set(0, 0.45, 0);
  group.add(slide);

  const barrel = new THREE.Mesh(new THREE.CylinderGeometry(0.08, 0.08, 2.35, 24), accentMat);
  barrel.rotation.z = Math.PI / 2;
  barrel.position.set(0.08, 0.42, 0);
  group.add(barrel);

  const frame = new THREE.Mesh(new THREE.BoxGeometry(2.0, 0.22, 0.32), polymerMat);
  frame.position.set(-0.05, 0.18, 0);
  group.add(frame);

  const grip = new THREE.Mesh(new THREE.BoxGeometry(0.45, 0.95, 0.3), polymerMat);
  grip.position.set(-0.7, -0.35, 0);
  grip.rotation.z = 0.22;
  group.add(grip);

  return group;
}

export default function Viewer3D({ scene3D, titre }) {
  const mountRef = useRef(null);
  const [status, setStatus] = useState('loading');
  const [wireframe, setWireframe] = useState(false);
  const [autoRotate, setAutoRotate] = useState(true);

  useEffect(() => {
    const container = mountRef.current;
    if (!container || !scene3D) return;

    setStatus('loading');
    const width = container.clientWidth || 640;
    const height = container.clientHeight || 420;

    const scene = new THREE.Scene();
    scene.background = new THREE.Color(0x0b0f19);

    const camera = new THREE.PerspectiveCamera(45, width / height, 0.1, 100);
    camera.position.set(2.8, 1.4, 3.4);

    const renderer = new THREE.WebGLRenderer({ antialias: true });
    renderer.setSize(width, height);
    renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
    container.innerHTML = '';
    container.appendChild(renderer.domElement);

    const controls = new OrbitControls(camera, renderer.domElement);
    controls.enableDamping = true;
    controls.autoRotate = autoRotate;
    controls.autoRotateSpeed = 1.6;

    const ambient = new THREE.AmbientLight(0xffffff, 0.8);
    scene.add(ambient);

    const keyLight = new THREE.DirectionalLight(0xffffff, 1.8);
    keyLight.position.set(5, 8, 5);
    scene.add(keyLight);

    const rimLight = new THREE.DirectionalLight(0x38bdf8, 0.9);
    rimLight.position.set(-5, 3, -4);
    scene.add(rimLight);

    const grid = new THREE.GridHelper(8, 16, 0x334155, 0x1e293b);
    grid.position.y = -1.0;
    scene.add(grid);

    const applyTransformAndWireframe = (obj) => {
      const s = scene3D.echelle > 0 ? scene3D.echelle : 1.0;
      obj.scale.set(s, s, s);
      obj.position.set(scene3D.posX || 0, scene3D.posY || 0, scene3D.posZ || 0);
      obj.traverse((child) => {
        if (child.isMesh && child.material) {
          child.material.wireframe = wireframe;
        }
      });
      scene.add(obj);
    };

    const modelPath = scene3D.urlModele.startsWith('/') ? scene3D.urlModele : '/' + scene3D.urlModele;

    if (scene3D.formatWeb === 'OBJ') {
      const loader = new OBJLoader();
      loader.load(
        modelPath,
        (obj) => { applyTransformAndWireframe(obj); setStatus('loaded'); },
        undefined,
        () => { applyTransformAndWireframe(createFallbackMesh()); setStatus('fallback'); }
      );
    } else {
      const loader = new GLTFLoader();
      loader.load(
        modelPath,
        (gltf) => { applyTransformAndWireframe(gltf.scene); setStatus('loaded'); },
        undefined,
        () => { applyTransformAndWireframe(createFallbackMesh()); setStatus('fallback'); }
      );
    }

    let frameId;
    const animate = () => {
      frameId = requestAnimationFrame(animate);
      controls.update();
      renderer.render(scene, camera);
    };
    animate();

    const handleResize = () => {
      if (!container) return;
      camera.aspect = container.clientWidth / container.clientHeight;
      camera.updateProjectionMatrix();
      renderer.setSize(container.clientWidth, container.clientHeight);
    };
    window.addEventListener('resize', handleResize);

    return () => {
      cancelAnimationFrame(frameId);
      window.removeEventListener('resize', handleResize);
      controls.dispose();
      renderer.dispose();
    };
  }, [scene3D, wireframe, autoRotate]);

  return (
    <div className="viewer-wrapper">
      <div className="viewer-toolbar">
        <span className="viewer-badge">
          {scene3D.formatWeb} • {scene3D.urlModele} (échelle {scene3D.echelle})
        </span>
        <div className="viewer-actions">
          <button onClick={() => setAutoRotate((v) => !v)}>
            {autoRotate ? 'Pause rotation' : 'Rotation auto'}
          </button>
          <button onClick={() => setWireframe((v) => !v)}>
            {wireframe ? 'Rendu plein' : 'Filaire'}
          </button>
        </div>
      </div>

      <div ref={mountRef} className="viewer-canvas" aria-label={titre} />

      {status === 'fallback' && (
        <div className="viewer-info">
          Gabarit 3D de démonstration affiché : placez votre fichier réel dans{' '}
          <code>public/{scene3D.urlModele}</code> pour charger le modèle complet.
        </div>
      )}
    </div>
  );
}
