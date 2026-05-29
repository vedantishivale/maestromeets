# 3D Human Body Map Viewer - Export

This is a standalone, lightweight, and framework-agnostic export of the 3D Human Body Map viewer, specifically designed to easily integrate into any web project.

## Contents
* `index.html` - A complete, self-contained demonstration showing exactly how to include the dependencies, place the container, and interact with the logic.
* `three-viewer.js` - The core logic that renders the 3D scene, loads the model, and plots the risk arrows dynamically based on data.
* `models/human_body.obj` - The 3D geometry file loaded by the script.

## Integration Instructions

1. **Copy the Files**: Copy `three-viewer.js` and the `models` folder into your project's static/public directory.
2. **Add Dependencies**: Include Three.js and its loaders via CDN in your HTML. (See `index.html` section `1`).
3. **Mount Point**: Create an empty `div` with an ID (e.g., `<div id="bodyMapContainer"></div>`) where you want the 3D viewer to render. (See `index.html` sections `2` & `3`).
4. **Initialize**: Call `window.initBodyViewer(document.getElementById('bodyMapContainer'), [])` inside a DOMContentLoaded listener. (See `index.html` section `5`).
5. **Update Data**: Whenever you want to place warning arrows on the body, simply call:
   ```javascript
   window.updateBodyViewer([
       { organ: "heart", severity: "high" },
       { organ: "lungs", severity: "moderate" }
   ]);
   ```
   *Note: Use an empty array `[]` to clear all markers.*

Enjoy integrating the 3D Body Map!
