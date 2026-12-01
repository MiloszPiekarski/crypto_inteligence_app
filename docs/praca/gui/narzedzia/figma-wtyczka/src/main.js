// biome-ignore-all lint/correctness/noUnusedVariables: pliki src/*.js są łączone w jeden code.js (build.py); funkcje są używane w innych plikach.
function esc(s) {
  return String(s).replace(/&/g, "&amp;").replace(/</g, "&lt;");
}
(async () => {
  let msg;
  try {
    switch (figma.command) {
      case "strony":
        msg = await krokStrony();
        break;
      case "zmienne":
        msg = await krokZmienne();
        break;
      case "lofi":
        msg = await krokLofi();
        break;
      case "komponenty":
        msg = await krokKomponenty();
        break;
      case "hifi1":
        msg = await krokHifi("hifi/przeglad-dane");
        break;
      case "hifi":
        msg = await krokHifi();
        break;
      case "eksport":
        await krokEksport();
        return;
      case "sprawdz":
        msg = await krokSprawdz();
        break;
      default:
        msg = `Nieznana komenda ${figma.command}`;
    }
    msg = `OK\n${msg}`;
  } catch (e) {
    msg = `BŁĄD: ${e?.stack ? e.stack : e}`;
  }
  figma.showUI(
    `<pre style="font:13px Menlo,monospace;white-space:pre-wrap;margin:8px">${esc(msg)}</pre>`,
    {
      width: 1000,
      height: 700,
      title: `GoatCash: ${figma.command}`,
    },
  );
})();
