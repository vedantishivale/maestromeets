// body-three-viewer.js — 3D human model (from 3d_viewer_export) with directional organ arrows + in-scene labels.

(function () {
  if (!window.THREE) {
    console.warn('[3D Viewer] THREE.js not found on window, skipping init.');
    return;
  }

  const { THREE } = window;
  const OBJLoader = window.THREE.OBJLoader || THREE.OBJLoader;
  const OrbitControls = window.THREE.OrbitControls || THREE.OrbitControls;

  let scene, camera, renderer, controls;
  let modelRoot = null;
  let meshMap = {};
  let markers = [];
  let activeTargets = [];
  let overlayListener = null;
  let containerEl = null;
  let clock = new THREE.Clock();
  let pendingFlags = null;

  const OBJ_URL_CANDIDATES = [
    '/static/models/human_body.obj',         // FastAPI static mount from frontend/
    '/models/human_body.obj',                // direct frontend path (some dev servers)
    '/static/static/models/human_body.obj',  // compatibility with nested static folder
  ];

  // human_body.obj is typically one mesh named "Group1" — no per-organ names. We place markers
  // using bounding-box fractions (front-facing upright humanoid), then parent them to the model.
  const ORGAN_BBOX_FRAC = {
    thyroid: { fx: 0.5, fy: 0.88, fz: 0.52 },
    heart: { fx: 0.46, fy: 0.7, fz: 0.52 },
    lungs: { fx: 0.5, fy: 0.73, fz: 0.5 },
    liver: { fx: 0.4, fy: 0.56, fz: 0.48 },
    kidney: { fx: 0.5, fy: 0.46, fz: 0.48 },
    metabolic: { fx: 0.5, fy: 0.54, fz: 0.5 },
    electrolytes: { fx: 0.53, fy: 0.61, fz: 0.5 },
    immune: { fx: 0.5, fy: 0.62, fz: 0.46 },
    blood: { fx: 0.5, fy: 0.68, fz: 0.52 },
    body: { fx: 0.5, fy: 0.58, fz: 0.5 },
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

  function clearMarkers() {
    markers.forEach((m) => {
      if (m.parent) m.parent.remove(m);
    });
    markers = [];
  }

  function createTextSprite(text, colorHex) {
    const canvas = document.createElement('canvas');
    canvas.width = 512;
    canvas.height = 128;
    const ctx = canvas.getContext('2d');
    if (!ctx) return null;

    const accent = `#${colorHex.toString(16).padStart(6, '0')}`;
    ctx.fillStyle = 'rgba(255, 255, 255, 0.92)';
    ctx.strokeStyle = accent;
    ctx.lineWidth = 4;

    const x = 8;
    const y = 8;
    const w = canvas.width - 16;
    const h = canvas.height - 16;
    const r = 16;
    ctx.beginPath();
    ctx.moveTo(x + r, y);
    ctx.lineTo(x + w - r, y);
    ctx.quadraticCurveTo(x + w, y, x + w, y + r);
    ctx.lineTo(x + w, y + h - r);
    ctx.quadraticCurveTo(x + w, y + h, x + w - r, y + h);
    ctx.lineTo(x + r, y + h);
    ctx.quadraticCurveTo(x, y + h, x, y + h - r);
    ctx.lineTo(x, y + r);
    ctx.quadraticCurveTo(x, y, x + r, y);
    ctx.closePath();
    ctx.fill();
    ctx.stroke();

    ctx.fillStyle = '#1e272e';
    ctx.font = '700 34px Inter, Arial, sans-serif';
    ctx.textBaseline = 'middle';
    ctx.fillText(text, 24, canvas.height / 2);

    const texture = new THREE.CanvasTexture(canvas);
    texture.needsUpdate = true;
    const material = new THREE.SpriteMaterial({
      map: texture,
      transparent: true,
      depthTest: true,
      depthWrite: false,
      sizeAttenuation: true,
    });
    const sprite = new THREE.Sprite(material);
    sprite.scale.set(0.42, 0.105, 1);
    return sprite;
  }

  function worldPointForOrgan(organKey) {
    modelRoot.updateMatrixWorld(true);
    const box = new THREE.Box3().setFromObject(modelRoot);
    const f = ORGAN_BBOX_FRAC[organKey] || ORGAN_BBOX_FRAC.body;
    return new THREE.Vector3(
      THREE.MathUtils.lerp(box.min.x, box.max.x, f.fx),
      THREE.MathUtils.lerp(box.min.y, box.max.y, f.fy),
      THREE.MathUtils.lerp(box.min.z, box.max.z, f.fz)
    );
  }

  function addOrganMarker(organFlag) {
    const worldPos = worldPointForOrgan(organFlag.organ);
    const localPos = modelRoot.worldToLocal(worldPos.clone());

    const box = new THREE.Box3().setFromObject(modelRoot);
    const modelCenterW = new THREE.Vector3();
    box.getCenter(modelCenterW);
    const centerLocal = modelRoot.worldToLocal(modelCenterW.clone());
    const outward = localPos.clone().sub(centerLocal).normalize();
    if (outward.lengthSq() < 1e-6) outward.set(0, 0, 1);

    const severity = (organFlag.severity || 'low').toLowerCase();
    const color = severity === 'high' ? 0xff4444 : severity === 'moderate' ? 0xffd24d : 0x6bd4ff;

    const g = new THREE.Group();
    g.position.copy(localPos);
    modelRoot.add(g);
    markers.push(g);

    const sphereR = 0.055;
    const sphereMat = new THREE.MeshStandardMaterial({
      color: color,
      emissive: color,
      emissiveIntensity: 0.9,
      metalness: 0.15,
      roughness: 0.35,
    });
    const sphere = new THREE.Mesh(new THREE.SphereGeometry(sphereR, 20, 20), sphereMat);
    sphere.position.copy(outward.clone().multiplyScalar(-sphereR * 0.35));
    g.add(sphere);

    const arrowLen = 0.14;
    const arrowOrigin = outward.clone().multiplyScalar(-0.06);
    const arrow = new THREE.ArrowHelper(outward, arrowOrigin, arrowLen, color, 0.065, 0.032);
    g.add(arrow);

    const label = (organFlag.risk_name || organFlag.organ || 'Issue').toUpperCase();
    const sprite = createTextSprite(label, color);
    if (sprite) {
      sprite.position.copy(outward.clone().multiplyScalar(arrowLen + 0.1));
      g.add(sprite);
    }

    activeTargets.push({ flag: organFlag, target: g });
  }

  function applyOrganFlags(organFlags) {
    if (!scene || !modelRoot) return;
    clearMarkers();
    activeTargets = [];
    if (!Array.isArray(organFlags) || organFlags.length === 0) return;

    organFlags.forEach((flag) => {
      if (!ORGAN_BBOX_FRAC[flag.organ]) return;
      addOrganMarker(flag);
    });
  }

  function emitOverlayPositions() {
    if (!overlayListener || !camera || !containerEl || !activeTargets.length) return;
    const rectW = containerEl.clientWidth || 1;
    const rectH = containerEl.clientHeight || 1;
    const out = [];
    const tmp = new THREE.Vector3();
    modelRoot.updateMatrixWorld(true);
    activeTargets.forEach((item) => {
      item.target.getWorldPosition(tmp);
      const projected = tmp.clone().project(camera);
      const onScreen =
        projected.z > -1 &&
        projected.z < 1 &&
        projected.x >= -1.05 &&
        projected.x <= 1.05 &&
        projected.y >= -1.05 &&
        projected.y <= 1.05;
      out.push({
        organ: item.flag.organ,
        severity: item.flag.severity || 'low',
        risk_name: item.flag.risk_name || item.flag.organ || 'Issue',
        xPct: ((projected.x + 1) * 0.5) * 100,
        yPct: ((1 - projected.y) * 0.5) * 100,
        onScreen,
        width: rectW,
        height: rectH,
      });
    });
    overlayListener(out);
  }

  function flushPendingFlags() {
    if (pendingFlags === null) return;
    const f = pendingFlags;
    pendingFlags = null;
    applyOrganFlags(f);
  }

  function initScene(container) {
    containerEl = container;
    scene = new THREE.Scene();
    scene.background = new THREE.Color(0xf0fdf4);

    const w = container.clientWidth || 600;
    const h = container.clientHeight || 400;
    camera = new THREE.PerspectiveCamera(45, w / h, 0.1, 100);
    camera.position.set(0, 1.6, 3);

    renderer = new THREE.WebGLRenderer({ antialias: true, alpha: false });
    renderer.setSize(w, h);
    renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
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
      controls.enableZoom = false;
      controls.enablePan = false;
      controls.target.set(0, 1.4, 0);
    } else {
      controls = null;
    }

    function onModelLoaded(root) {
      modelRoot = root;
      let meshCount = 0;

      modelRoot.traverse((obj) => {
        if (obj.isMesh) {
          meshCount += 1;
          obj.castShadow = true;
          obj.receiveShadow = true;
          obj.material = new THREE.MeshStandardMaterial({
            color: 0x5a8f6b,
            metalness: 0.1,
            roughness: 0.6,
            side: THREE.DoubleSide,
          });
          if (obj.geometry && !obj.geometry.attributes.normal) obj.geometry.computeVertexNormals();
        }
      });

      if (meshCount === 0) {
        const fallbackGeom = new THREE.CylinderGeometry(0.35, 0.35, 1.2, 16);
        const fallbackMat = new THREE.MeshStandardMaterial({ color: 0x9fb5ff, roughness: 0.7 });
        const fallback = new THREE.Mesh(fallbackGeom, fallbackMat);
        fallback.name = 'fallback_body';
        modelRoot = new THREE.Group();
        modelRoot.add(fallback);
      }

      const box = new THREE.Box3().setFromObject(modelRoot);
      const size = new THREE.Vector3();
      box.getSize(size);
      const maxDim = Math.max(size.x, size.y, size.z) || 1;
      const scale = 2.95 / maxDim;
      modelRoot.scale.setScalar(scale);

      const center = new THREE.Vector3();
      box.getCenter(center);
      modelRoot.position.sub(center.multiplyScalar(scale));
      modelRoot.position.y += 0.8;

      scene.add(modelRoot);
      meshMap = buildMeshMap(modelRoot);

      const fittedBox = new THREE.Box3().setFromObject(modelRoot);
      const fittedSize = new THREE.Vector3();
      const fittedCenter = new THREE.Vector3();
      fittedBox.getSize(fittedSize);
      fittedBox.getCenter(fittedCenter);
      const maxSize = Math.max(fittedSize.x, fittedSize.y, fittedSize.z) || 1;
      const fov = camera.fov * (Math.PI / 180);
      const cameraDistance = Math.abs(maxSize / (2 * Math.tan(fov / 2))) * 1.2;
      camera.position.set(fittedCenter.x, fittedCenter.y + maxSize * 0.1, fittedCenter.z + cameraDistance);

      if (controls) {
        controls.target.copy(fittedCenter);
        controls.minDistance = cameraDistance;
        controls.maxDistance = cameraDistance;
        controls.update();
      } else {
        camera.lookAt(fittedCenter);
      }

      flushPendingFlags();
    }

    function showFallbackBody() {
      modelRoot = new THREE.Group();
      const geom = new THREE.CylinderGeometry(0.35, 0.35, 1.2, 16);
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

    if (!OBJLoader) {
      showFallbackBody();
    } else {
      const objLoader = new OBJLoader();
      const tryLoad = (idx) => {
        if (idx >= OBJ_URL_CANDIDATES.length) {
          showFallbackBody();
          return;
        }
        const url = OBJ_URL_CANDIDATES[idx];
        objLoader.load(
          url,
          (obj) => onModelLoaded(obj),
          undefined,
          () => tryLoad(idx + 1)
        );
      };
      tryLoad(0);
    }

    window.addEventListener('resize', onWindowResize);
    animate();
  }

  function onWindowResize() {
    if (!containerEl || !camera || !renderer) return;
    const w = containerEl.clientWidth;
    const h = containerEl.clientHeight;
    if (w < 1 || h < 1) return;
    camera.aspect = w / h;
    camera.updateProjectionMatrix();
    renderer.setSize(w, h);
  }

  function animate() {
    requestAnimationFrame(animate);
    const delta = clock.getDelta();
    if (controls) controls.update(delta);
    renderer.render(scene, camera);
    emitOverlayPositions();
  }

  function initBodyViewer(container, organFlags) {
    if (!container) return;
    pendingFlags = Array.isArray(organFlags) ? organFlags.slice() : [];
    if (!scene) initScene(container);
    else flushPendingFlags();
  }

  function updateBodyViewer(organFlags) {
    const flags = Array.isArray(organFlags) ? organFlags.slice() : [];
    if (!scene || !modelRoot) {
      pendingFlags = flags;
      return;
    }
    pendingFlags = null;
    applyOrganFlags(flags);
  }

  window.initBodyViewer = initBodyViewer;
  window.updateBodyViewer = updateBodyViewer;
  window.setBodyViewerOverlayListener = function (listener) {
    overlayListener = typeof listener === 'function' ? listener : null;
  };
})();
