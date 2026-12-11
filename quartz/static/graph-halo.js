// Graph label halo.
//
// The graph plugin draws page names on a canvas with PixiJS, so CSS
// (text-shadow, -webkit-text-stroke) can't reach them. The plugin loads PixiJS
// as the global window.PIXI and creates each label with `new PIXI.Text(...)`
// when it is first shown. This script swaps PIXI.Text for a subclass that adds
// a thin outline in the page background colour behind the letters, so a label
// stays readable where it crosses links and nodes.
//
// Light theme: dark text with a light halo. Dark theme: light text with a dark
// halo. The graph redraws on theme change, so new labels pick up the new colour.
//
// Loaded through the `analytics` setting in quartz.config.yaml (the only
// setting that loads a script without a copy of Quartz). If it ever fails to
// load, the graph still works, just without the halo.
(function () {
  "use strict";

  var HALO_WIDTH = 3; // px; the stroke is centred on the glyph edge, so ~1.5px shows

  function haloColor() {
    var v = getComputedStyle(document.documentElement).getPropertyValue("--light").trim();
    return v || "#faf8f8";
  }

  function patch(PIXI) {
    if (!PIXI || typeof PIXI.Text !== "function" || PIXI.Text.__graphHalo) return;
    var Base = PIXI.Text;
    class HaloText extends Base {
      constructor(options) {
        if (options && typeof options === "object" && options.style && !options.style.stroke) {
          options = Object.assign({}, options, {
            style: Object.assign({}, options.style, {
              stroke: { color: haloColor(), width: HALO_WIDTH, join: "round" },
            }),
          });
        }
        super(options);
      }
    }
    HaloText.__graphHalo = true;
    try {
      PIXI.Text = HaloText;
    } catch (e) {
      // Read-only export in some future PixiJS build: leave labels as they are.
    }
  }

  if (window.PIXI) {
    patch(window.PIXI);
    return;
  }

  // PixiJS not loaded yet: catch the moment its script sets window.PIXI.
  var stored;
  try {
    Object.defineProperty(window, "PIXI", {
      configurable: true,
      enumerable: true,
      get: function () {
        return stored;
      },
      set: function (value) {
        stored = value;
        patch(value);
      },
    });
  } catch (e) {
    // Fall back to checking for a short while.
    var tries = 0;
    var timer = setInterval(function () {
      if (window.PIXI || ++tries > 600) {
        clearInterval(timer);
        patch(window.PIXI);
      }
    }, 100);
  }
})();
