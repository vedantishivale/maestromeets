// three-viewer.js
// Lightweight 3D human model viewer with organ arrows for MedInsight AI.

(function () {
  if (!window.THREE) {
    console.warn('[3D Viewer] THREE.js not found on window, skipping init.');
    return;
  }

  const { THREE } = window;
  const GLTFLoader = window.THREE.GLTFLoader || THREE.GLTFLoader;
  const OBJLoader = window.THREE.OBJLoader || THREE.OBJLoader;
  const OrbitControls = window.THREE.OrbitControls || THREE.OrbitControls;

  let scene, camera, renderer, controls;
  let modelRoot = null;
  let meshMap = {};
  let arrows = [];
  let containerEl = null;
  let clock = new THREE.Clock();

  // Map our abstract organ keys to mesh-name keywords and approximate offsets.
  const ORGAN_ANCHORS = {
    lungs: { keywords: ['lung', 'chest'], offset: new THREE.Vector3(0, 0.05, 0.2) },
    heart: { keywords: ['heart'], offset: new THREE.Vector3(0.05, 0.0, 0.25) },
    liver: { keywords: ['liver'], offset: new THREE.Vector3(0.1, -0.05, 0.25) },
    kidney: { keywords: ['kidney'], offset: new THREE.Vector3(0.15, -0.1, 0.2) },
    thyroid: { keywords: ['neck', 'thyroid'], offset: new THREE.Vector3(0, 0.12, 0.25) },
    metabolic: { keywords: ['body', 'torso', 'abdomen'], offset: new THREE.Vector3(0, -0.05, 0.3) },
    electrolytes: { keywords: ['body', 'torso', 'skin'], offset: new THREE.Vector3(-0.1, -0.05, 0.3) },
    immune: { keywords: ['spine', 'back', 'body'], offset: new THREE.Vector3(-0.05, 0.0, -0.25) },
    blood: { keywords: ['vein', 'artery', 'blood'], offset: new THREE.Vector3(0, 0.0, 0.3) },
    body: { keywords: ['body', 'character', 'mesh'], offset: new THREE.Vector3(0, 0.0, 0.3) },
  };

  function buildMeshMap(root) {
    const map = {};
    const names = new Set();
    root.traverse((obj) => {
      if (obj.isMesh) {
        const n = obj.name || '(unnamed_mesh)';
        map[n] = obj;
        names.add(n);
      }
    });

    console.group('[3D Model] Available mesh names');
    Array.from(names).forEach((n) => console.log(' -', n));
    console.groupEnd();

    return map;
  }

  function findMeshByKeywords(keywords) {
    if (!meshMap) return null;
    const lowerKeywords = keywords.map((k) => k.toLowerCase());
    for (const [name, mesh] of Object.entries(meshMap)) {
      const ln = name.toLowerCase();
      if (lowerKeywords.some((k) => ln.includes(k))) {
        return mesh;
      }
    }
    return null;
  }

  function clearArrows() {
    if (!scene) return;
    arrows.forEach((a) => scene.remove(a));
    arrows = [];
  }

  function addArrowAtMesh(mesh, organFlag) {
    if (!mesh) return;
    const box = new THREE.Box3().setFromObject(mesh);
    const center = new THREE.Vector3();
    box.getCenter(center);

    const organInfo = ORGAN_ANCHORS[organFlag.organ] || ORGAN_ANCHORS.body;
    const offset = organInfo.offset || new THREE.Vector3(0, 0.1, 0.3);
    const worldPos = center.clone().add(offset);

    const dir = offset.clone().normalize();
    const length = 0.2;
    const color =
      organFlag.severity === 'high'
        ? 0xff4444
        : organFlag.severity === 'moderate'
        ? 0xffaa33
        : 0x00aaff;

    const arrow = new THREE.ArrowHelper(dir.normalize(), worldPos, length, color, 0.08, 0.04);
    scene.add(arrow);
    arrows.push(arrow);
  }

  function applyOrganFlags(organFlags) {
    if (!scene || !modelRoot || !meshMap) return;
    clearArrows();
    if (!Array.isArray(organFlags) || organFlags.length === 0) return;

    organFlags.forEach((flag) => {
      const anchor = ORGAN_ANCHORS[flag.organ];
      if (!anchor) return;
      const mesh = findMeshByKeywords(anchor.keywords);
      if (!mesh) {
        console.warn('[3D Model] No mesh found for organ', flag.organ, 'keywords:', anchor.keywords);
        return;
      }
      addArrowAtMesh(mesh, flag);
    });
  }

  function initScene(container) {
    containerEl = container;
    scene = new THREE.Scene();
    scene.background = new THREE.Color(0x0b1020);

    const w = container.clientWidth || 600;
    const h = container.clientHeight || 400;

    camera = new THREE.PerspectiveCamera(45, w / h, 0.1, 100);
    camera.position.set(0, 1.6, 3);

    renderer = new THREE.WebGLRenderer({ antialias: true });
    renderer.setSize(w, h);
    renderer.setPixelRatio(window.devicePixelRatio || 1);
    container.appendChild(renderer.domElement);

    const hemi = new THREE.HemisphereLight(0xffffff, 0x222233, 1.2);
    hemi.position.set(0, 1, 0);
    scene.add(hemi);

    const dir = new THREE.DirectionalLight(0xffffff, 1.2);
    dir.position.set(2, 4, 2);
    scene.add(dir);

    const fill = new THREE.DirectionalLight(0xffffff, 0.7);
    fill.position.set(-2, 2, -1);
    scene.add(fill);

    if (OrbitControls) {
      controls = new OrbitControls(camera, renderer.domElement);
      controls.enableDamping = true;
      controls.dampingFactor = 0.05;
      controls.target.set(0, 1.4, 0);
    } else {
      console.warn('[3D Viewer] OrbitControls unavailable; continuing without controls.');
      controls = null;
    }

    // Prefer OBJ if available in your project
    const objPath = '/static/model/human_body.obj';
    const glbPath = '/static/models/human_body.glb';

    function onModelLoaded(root) {
      modelRoot = root;
      let meshCount = 0;

      modelRoot.traverse((obj) => {
        if (obj.isMesh) {
          meshCount += 1;
          obj.castShadow = true;
          obj.receiveShadow = true;
          // Force a visible, lit, double-sided material so OBJ is never "invisible".
          obj.material = new THREE.MeshStandardMaterial({
            color: 0xcfd8ff,
            metalness: 0.05,
            roughness: 0.8,
            side: THREE.DoubleSide,
          });
          if (obj.geometry && !obj.geometry.attributes.normal) {
            obj.geometry.computeVertexNormals();
          }
        }
      });

      if (meshCount === 0) {
        console.warn('[3D Model] Loaded object has 0 meshes; showing fallback debug body.');
        const fallbackGeom = new THREE.CapsuleGeometry(0.35, 1.2, 8, 16);
        const fallbackMat = new THREE.MeshStandardMaterial({ color: 0x9fb5ff, roughness: 0.7 });
        const fallback = new THREE.Mesh(fallbackGeom, fallbackMat);
        fallback.name = 'fallback_body';
        modelRoot = new THREE.Group();
        modelRoot.add(fallback);
      }

      // Center and scale model
      const box = new THREE.Box3().setFromObject(modelRoot);
      const size = new THREE.Vector3();
      box.getSize(size);
      const maxDim = Math.max(size.x, size.y, size.z) || 1;
      const desiredHeight = 2.0;
      const scale = desiredHeight / maxDim;
      modelRoot.scale.setScalar(scale);

      const center = new THREE.Vector3();
      box.getCenter(center);
      modelRoot.position.sub(center.multiplyScalar(scale));
      modelRoot.position.y += 0.8;

      scene.add(modelRoot);
      meshMap = buildMeshMap(modelRoot);

      // Auto-fit camera to model size so it's always visible.
      const fittedBox = new THREE.Box3().setFromObject(modelRoot);
      const fittedSize = new THREE.Vector3();
      const fittedCenter = new THREE.Vector3();
      fittedBox.getSize(fittedSize);
      fittedBox.getCenter(fittedCenter);
      const maxSize = Math.max(fittedSize.x, fittedSize.y, fittedSize.z) || 1;
      const fov = camera.fov * (Math.PI / 180);
      let cameraDistance = Math.abs(maxSize / (2 * Math.tan(fov / 2)));
      cameraDistance *= 1.6;
      camera.position.set(fittedCenter.x, fittedCenter.y + maxSize * 0.1, fittedCenter.z + cameraDistance);
      if (controls) {
        controls.target.copy(fittedCenter);
        controls.update();
      } else {
        camera.lookAt(fittedCenter);
      }
    }

    function showFallbackBody(reason) {
      console.warn('[3D Model] Showing fallback body:', reason);
      modelRoot = new THREE.Group();
      const geom = new THREE.CapsuleGeometry(0.35, 1.2, 8, 16);
      const mat = new THREE.MeshStandardMaterial({
        color: 0x9fb5ff,
        roughness: 0.7,
        metalness: 0.05,
        side: THREE.DoubleSide,
      });
      const mesh = new THREE.Mesh(geom, mat);
      mesh.name = 'fallback_body';
      modelRoot.add(mesh);
      onModelLoaded(modelRoot);
    }

    function loadGlb() {
      const gltfLoader = new THREE.GLTFLoader();
      gltfLoader.load(
        glbPath,
        (gltf) => onModelLoaded(gltf.scene),
        undefined,
        (err) => console.error('[3D Model] Failed to load GLB:', err)
      );
    }

    // Load OBJ if OBJLoader exists; otherwise fall back to GLB.
    if (OBJLoader) {
      const objLoader = new OBJLoader();
      objLoader.load(
        objPath,
        (obj) => onModelLoaded(obj),
        undefined,
        (err) => {
          console.warn('[3D Model] Failed to load OBJ, falling back to GLB.', err);
          // Try GLB; if it also fails, render fallback so area is never blank.
          const gltfLoader = new THREE.GLTFLoader();
          gltfLoader.load(
            glbPath,
            (gltf) => onModelLoaded(gltf.scene),
            undefined,
            () => showFallbackBody('OBJ and GLB both failed')
          );
        }
      );
    } else {
      console.warn('[3D Viewer] OBJLoader not found. Falling back to GLB.');
      const gltfLoader = new THREE.GLTFLoader();
      gltfLoader.load(
        glbPath,
        (gltf) => onModelLoaded(gltf.scene),
        undefined,
        () => showFallbackBody('OBJLoader unavailable and GLB failed')
      );
    }

    window.addEventListener('resize', onWindowResize);
    animate();
  }

  function onWindowResize() {
    if (!containerEl || !camera || !renderer) return;
    const w = containerEl.clientWidth;
    const h = containerEl.clientHeight;
    camera.aspect = w / h;
    camera.updateProjectionMatrix();
    renderer.setSize(w, h);
  }

  function animate() {
    requestAnimationFrame(animate);
    const delta = clock.getDelta();
    if (controls) controls.update(delta);
    if (renderer && scene && camera) {
      renderer.render(scene, camera);
    }
  }

  /**
   * Public API: initialize viewer and set initial flags.
   */
  function initBodyViewer(container, organFlags) {
    if (!container) return;
    if (!scene) {
      initScene(container);
    }
    if (Array.isArray(organFlags)) {
      // Delay application slightly until model is loaded.
      const check = () => {
        if (modelRoot && meshMap && Object.keys(meshMap).length > 0) {
          applyOrganFlags(organFlags);
        } else {
          setTimeout(check, 300);
        }
      };
      check();
    }
  }

  /**
   * Public API: update organ flags when new report is loaded.
   */
  function updateBodyViewer(organFlags) {
    if (!scene || !modelRoot || !meshMap) return;
    applyOrganFlags(organFlags || []);
  }

  window.initBodyViewer = initBodyViewer;
  window.updateBodyViewer = updateBodyViewer;
})();

