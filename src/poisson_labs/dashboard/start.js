/* Start: draw the address asked for once the page's own files have loaded, both faces among
   them, and check the local server every 5 seconds. The page's calls wait for its files, so a
   slow answer never holds a font back, and no font is still loading when a reader moves on. */
(function () {
  "use strict";
  const PL = window.PL;
  let begun = false;
  const begin = () => {
    if (begun) return;
    begun = true;
    PL.startLiveness();
    PL.render().catch(() => undefined);
  };
  const faces = () => {
    try {
      Promise.all([document.fonts.load('13.5px "Geist"'), document.fonts.load('12px "Geist Mono"')]).then(begin, begin);
    } catch (e) {
      begin();
    }
  };
  PL.showLoading();
  if (document.readyState === "complete") faces();
  else window.addEventListener("load", faces, { once: true });
})();
