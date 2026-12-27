/* The page's own words, in English (the default) and in French, and the language of this device.
 * Those of the other languages are in words.js, all the parts' together (v_: picture.js, i_: infos.js).
 *
 * Until one is chosen on this device (Settings, « Interface », « Language »), the page speaks English; the
 * browser's language plays no part. The choice is kept on this device; Kodi's own setting « Language » is
 * another one, which the page neither follows nor changes.
 *
 * In index.html: data-i18n="key" for the text of an element (its first words only, when it holds other
 * elements), data-i18n-title, data-i18n-label (aria-label), data-i18n-desc (aria-description) and
 * data-i18n-now (data-now, style.css's « en cours ») for its attributes. app.js asks Lang.t(key) for the
 * rest, and Lang.onChange() tells it when the language changes. Kodi's words come in each language from
 * Kodi itself (web.fixed_words): app.js localize() takes those of the language chosen.
 */
"use strict";
const Lang = (function () {
  const WORDS = Object.assign({
    en: {
      speaker_layout: "Speaker layout",
      settings: "Settings",
      full_screen: "Full screen",
      playback_info: "Playback info",
      close: "Close",
      view_default: "Default",
      view_front: "Front",
      view_top: "Top",
      view_side: "Side",
      room_locked: "Room locked: press to turn it by hand",
      room_unlocked: "Room unlocked: press to lock it",
      scene_3d: "3D scene",
      heatmap: "Heatmap",
      objects: "Objects",
      tab_audio: "Audio",
      heat_synced: "Synced with the main display",
      heat_own: "Customised on this device",
      heat_resync: "Resync",
      heat_resync_title: "Use the main display's choices again",
      heat_all: "Apply everywhere",
      heat_all_title: "Give these choices to the main display and the other devices",
      hold: "Hold to confirm",
      channels: "Channels",
      style: "Style",
      immersive: "Immersive sound",
      fog: "Fog",
      dots: "Motion",
      multichannel: "Multichannel sound",
      sheet: "Floor glow",
      balls: "Floor orbs",
      playing: "playing",
      colours: "Colours",
      weather: "Weather",
      neon: "Neon",
      vu_meter: "VU meter",
      custom: "Custom",
      language: "Language",
      black_background: "Black background",
      notches: "Equalizer scale marks",
      notches_under: "Every 10 dB",
      peaks: "Equalizer peak hold",
      peaks_under: "Bright line and shadow",
      // the play bar (transport.js)
      play_bar: "Playback bar",
      play_bar_under: "Pause, resume, skip forward or back",
      play: "Play",
      pause: "Pause",
      back_10: "Back 10 seconds",
      forward_10: "Forward 10 seconds",
      position: "Position in the video",
      display: "Display",
      remember: "Remember the last choice",
      remember_under: "Keeps the 3D view shown or hidden from one video to the next",
      leave_full: "Exit full screen",
      connecting: "Connecting to Kodi…",
      idle: "Waiting for playback",
      preparing: "Preparing…",
      late: "lagging",
      // the list of objects
      static_objects: "Static objects",
      moving_objects: "Moving objects",
      at_front: "front",
      height: "Height",
      // full screen
      safari_bar: "To hide Safari's bar as well: Share → Add to Home Screen, then open the page from its icon.",
      // the speaker layout window
      previous_value: "Previous value",
      next_value: "Next value",
      no_layout_yet: "Kodi has not sent the speaker layout yet. Try again in a moment.",
      no_kodi: "No connection to Kodi at the moment.",
      not_saved: "No connection to Kodi: nothing was saved.",
      save_failed: "Kodi could not save it. Try again.",
      // Kodi's settings
      reset_zero: "Reset to 0",
      shared_colours: "These colours are shared by every device",
      colour_less: "Remove a colour",
      colour_more: "Add a colour",
      // around the modules (shell.js)
      view_3d: "3D view",
      levels: "Levels",
      view_choices: "Choose what is shown",
    module_menu: "Module options",
      view_settings: "Settings of this view…",
      change: "Change",
      frames: "Frames",
      frames_under: "Show the frames around this one",
      frame_back: "Previous frame (hold to go on)",
      frame_next: "Next frame (hold to go on)",
      tab_hdr: "HDR",
      tab_infos: "Info",
      main_display: "Main display",
      main_display_under: "What is shown over the video",
      main_display_idle: "Available once a video is playing",
      hide: "Hide",
      show_scene: "3D view",
      show_heat: "Heatmap",
      show_hdr: "HDR heatmap",
      show_wide: "Wide gamut",
      show_tools: "HDR tools",
      show_board: "Dashboard",
      show_playback: "Playback info",
      edit: "Edit",
      edit_hint: "Drag a module to move it, its edges to resize it",
      undo: "Undo",
      original: "Original layout",
      delete_view: "Delete this view",
      sure: "Confirm?",
      sure_again: "Press again to delete this view",
      cancel: "Cancel",
      done: "Done",
      move: "Move",
      remove: "Remove",
      name: "Name",
      rename: "Name of this view",
      back: "Back",
      modules: "Modules",
      modules_hint: "Click to add, or drag to its place",
      modules_hint_tap: "Tap to add or remove",
      add_module: "Add a module",
      change_rows: "Edit these lines",
      new_view: "New view",
      new_short: "New",
      my_view: "My view",
      my_views: "My views",
      in_menu: "In the view selector",
      save: "Save",
      view_saved: "View saved",
      view_saved_menu: "View saved and available in the view selector",
      view_saved_cut: "View saved. Modules placed below the first page are not shown over the video.",
      view_here: "No connection to Kodi: the view is kept on this device for now.",
      views_most: "12 views at most: delete one to create another.",
      modules_most: "24 modules at most in a view",
      page_only: "On the web page only",
        start_from: "Start from",
      from_mix: "An overview",
      from_mix_under: "Sound, picture and info together, on this page",
      from_copy: "A copy",
      from_copy_under: "Of the view “%s”",
      from_none: "An empty view",
      from_none_under: "Add the modules you want",
      view_empty: "This view has no modules yet.",
      view_blank: "Choose modules in the list",
      smaller: "Back to the view",
      no_title: "Untitled video",
      under_scene: "Room, heatmap or binaural",
      under_meters: "Loudness of each channel",
      under_objects: "What is heard, and where",
      under_picture: "Heatmap, wide gamut or plain",
      under_wave: "Light across the image",
      under_parade: "Red, green and blue side by side",
      under_cie: "Colours in the diagram",
      under_vector: "Hue and saturation",
      under_histogram: "Share of each light level",
      under_time: "Peak and average over time",
      under_point: "One spot, measured",
      under_facts: "Peak, average, black, colours",
      under_play: "Pause, seek, frame by frame",
      general: "General",
      on_this_device: "On this device",
      set_scene: "Scene",
      set_speakers: "Speakers",
      set_binaural: "Binaural",
      set_heat: "Heatmap",
      set_window: "3D view",
      set_video: "HDR analysis",
      set_menu: "View selector",
      set_audio: "Audio",
      set_page: "Interface",
      set_versions: "Version history",
      menu_views: "Views offered",
      menu_note: "What the remote's shortcut offers. With a single view, it opens at once.",
      menu_one: "At least one view is needed",
      menu_shape: "Tiles",
      rounded: "Rounded",
      square: "Square",
      version_now: "installed",
      news_general: "General",
      news_sound: "Sound",
      news_picture: "Picture",
      news_interface: "Interface",
      news_web: "Web interface",
      news_fixes: "Fixes",
      playback: "Playback",
    },
    fr: {
      speaker_layout: "Disposition des enceintes",
      settings: "Paramètres",
      full_screen: "Plein écran",
      playback_info: "Infos de lecture",
      close: "Fermer",
      view_default: "Par défaut",
      view_front: "Face",
      view_top: "Dessus",
      view_side: "Côté",
      room_locked: "Pièce verrouillée : touchez pour pouvoir la tourner à la main",
      room_unlocked: "Pièce libre : touchez pour la verrouiller",
      scene_3d: "Scène 3D",
      heatmap: "Heatmap",
      objects: "Objets",
      tab_audio: "Audio",
      heat_synced: "Synchronisé avec la source principale",
      heat_own: "Personnalisé sur cet appareil",
      heat_resync: "Resynchroniser",
      heat_resync_title: "Reprendre les choix de la source principale",
      heat_all: "Appliquer partout",
      heat_all_title: "Donner ces choix à la source principale et aux autres appareils",
      hold: "Maintenir pour confirmer",
      channels: "Canaux",
      style: "Style",
      immersive: "Son immersif",
      fog: "Brouillard",
      dots: "Mouvement",
      multichannel: "Son multicanal",
      sheet: "Nappe",
      balls: "Billes au sol",
      playing: "en cours",
      colours: "Couleurs",
      weather: "Météo",
      neon: "Néon",
      vu_meter: "Vumètre",
      custom: "Personnalisée",
      language: "Langue",
      black_background: "Fond noir",
      notches: "Crans de l'égaliseur",
      notches_under: "Tous les 10 dB",
      peaks: "Crêtes de l'égaliseur",
      peaks_under: "Trait lumineux et ombre",
      play_bar: "Barre de lecture",
      play_bar_under: "Mettre en pause, reprendre, avancer ou reculer",
      play: "Lecture",
      pause: "Pause",
      back_10: "Reculer de 10 secondes",
      forward_10: "Avancer de 10 secondes",
      position: "Position dans la vidéo",
      display: "Affichage",
      remember: "Se souvenir du dernier choix",
      remember_under: "Garde la vue 3D affichée ou masquée d'une vidéo à l'autre",
      leave_full: "Quitter le plein écran",
      connecting: "Connexion à Kodi…",
      idle: "En attente",
      preparing: "Préparation…",
      late: "en retard",
      static_objects: "Objets statiques",
      moving_objects: "Objets dynamiques",
      at_front: "avant",
      height: "Hauteur",
      safari_bar: "Pour cacher aussi la barre de Safari : Partager → « Sur l'écran d'accueil », puis ouvrez la page avec son icône.",
      previous_value: "Valeur précédente",
      next_value: "Valeur suivante",
      no_layout_yet: "Kodi n'a pas encore envoyé la disposition des enceintes : réessayez dans un instant.",
      no_kodi: "Pas de liaison avec Kodi pour le moment.",
      not_saved: "Pas de liaison avec Kodi : rien n'a été enregistré.",
      save_failed: "Kodi n'a pas pu l'enregistrer : réessayez.",
      reset_zero: "Remettre à 0",
      shared_colours: "Ces couleurs sont communes à tous les appareils",
      colour_less: "Une couleur de moins",
      colour_more: "Une couleur de plus",
      // around the modules (shell.js)
      view_3d: "Vue 3D",
      levels: "Niveaux",
      view_choices: "Choisir ce qui est affiché",
    module_menu: "Options du module",
      view_settings: "Réglages de cette vue…",
      change: "Modifier",
      frames: "Images",
      frames_under: "Afficher les images autour de celle-ci",
      frame_back: "Image précédente (maintenir pour continuer)",
      frame_next: "Image suivante (maintenir pour continuer)",
      tab_hdr: "HDR",
      tab_infos: "Infos",
      main_display: "Source principale",
      main_display_under: "Ce qui s'affiche sur la vidéo",
      main_display_idle: "Disponible dès qu'une vidéo est en lecture",
      hide: "Masquer",
      show_scene: "Vue 3D",
      show_heat: "Heatmap",
      show_hdr: "Heatmap HDR",
      show_wide: "Couleurs étendues",
      show_tools: "Outils HDR",
      show_board: "Tableau de bord",
      show_playback: "Infos de lecture",
      edit: "Modifier",
      edit_hint: "Glissez un module pour le déplacer, ses bords pour le redimensionner",
      undo: "Annuler l'action",
      original: "Disposition d'origine",
      delete_view: "Supprimer la vue",
      sure: "Confirmer ?",
      sure_again: "Appuyez encore pour supprimer cette vue",
      cancel: "Annuler",
      done: "Terminer",
      move: "Déplacer",
      remove: "Retirer",
      name: "Nom",
      rename: "Nom de cette vue",
      back: "Retour",
      modules: "Modules",
      modules_hint: "Cliquez pour ajouter, ou glissez à sa place",
      modules_hint_tap: "Touchez pour ajouter ou retirer",
      add_module: "Ajouter un module",
      change_rows: "Modifier ces lignes",
      new_view: "Nouvelle vue",
      new_short: "Nouvelle",
      my_view: "Ma vue",
      my_views: "Mes vues",
      in_menu: "Dans le sélecteur de vues",
      save: "Enregistrer",
      view_saved: "Vue enregistrée",
      view_saved_menu: "Vue enregistrée, disponible dans le sélecteur de vues",
      view_saved_cut: "Vue enregistrée. Les modules placés sous la première page ne s'affichent pas sur la vidéo.",
      view_here: "Pas de liaison avec Kodi : la vue reste sur cet appareil en attendant.",
      views_most: "12 vues au maximum : supprimez-en une pour en créer une autre.",
      modules_most: "24 modules au maximum dans une vue",
      page_only: "Sur la page web seulement",
        start_from: "Partir de",
      from_mix: "Une vue d'ensemble",
      from_mix_under: "Le son, l'image et les infos réunis, sur cette page",
      from_copy: "Une copie",
      from_copy_under: "De la vue « %s »",
      from_none: "Une vue vide",
      from_none_under: "Ajoutez les modules de votre choix",
      view_empty: "Cette vue n'a pas encore de module.",
      view_blank: "Choisissez des modules dans la liste",
      smaller: "Revenir à la vue",
      no_title: "Vidéo sans titre",
      under_scene: "Pièce, heatmap ou binaural",
      under_meters: "Volume de chaque canal",
      under_objects: "Ce qu'on entend, et où",
      under_picture: "Heatmap, gamut ou image",
      under_wave: "Lumière sur la largeur de l'image",
      under_parade: "Rouge, vert et bleu côte à côte",
      under_cie: "Les couleurs dans le diagramme",
      under_vector: "Teinte et saturation",
      under_histogram: "Part de chaque niveau",
      under_time: "Pic et moyenne dans le temps",
      under_point: "Un point précis, mesuré",
      under_facts: "Pic, moyenne, noir, couleurs",
      under_play: "Pause, avance, image par image",
      general: "Général",
      on_this_device: "Sur cet appareil",
      set_scene: "Scène",
      set_speakers: "Enceintes",
      set_binaural: "Binaural",
      set_heat: "Heatmap",
      set_window: "Vue 3D",
      set_video: "Analyse HDR",
      set_menu: "Sélecteur de vues",
      set_audio: "Audio",
      set_page: "Interface",
      set_versions: "Historique des versions",
      menu_views: "Vues proposées",
      menu_note: "Ce que propose le raccourci de la télécommande. Avec une seule vue, elle s'ouvre directement.",
      menu_one: "Il faut au moins une vue",
      menu_shape: "Vignettes",
      rounded: "Arrondies",
      square: "Carrées",
      version_now: "installée",
      news_general: "Général",
      news_sound: "Son",
      news_picture: "Image",
      news_interface: "Interface",
      news_web: "Interface web",
      news_fixes: "Correctifs",
      playback: "Lecture",
    },
  }, OTHER_WORDS);
  const LANGUAGES = ["en", "fr", "de", "es", "it", "hu"], KEY = "spatialvision.language";
  function saved() {
    try { const k = localStorage.getItem(KEY); return LANGUAGES.includes(k) ? k : null; } catch (e) { return null; }
  }
  /** The browser's language, English for one without words here. */
  function browsers() { const k = String(navigator.language || "").slice(0, 2).toLowerCase(); return LANGUAGES.includes(k) ? k : "en"; }
  let now = saved() || browsers();  // until one is chosen on this device
  const listeners = [];

  /** The words of `key` in the language now, each %d or %s in turn replaced by one of `values`. */
  function t(key, ...values) {
    let text = WORDS[now][key];
    if (text === undefined) text = WORDS.en[key];
    if (text === undefined) return key;
    if (Array.isArray(text)) text = text[0];
    let k = 0;
    return values.length ? text.replace(/%[ds]/g, () => String(values[k++])) : text;
  }
  /** "%d" of `key` with that number, its plural if it has one: French from 2 on, Hungarian never, the others but for 1. */
  function n(key, count) {
    let text = WORDS[now][key];
    if (text === undefined) text = WORDS.en[key];
    if (Array.isArray(text)) text = text[text.length > 1 && (now === "fr" ? count > 1 : now === "hu" ? false : count !== 1) ? 1 : 0];
    return String(text).replace("%d", String(count));
  }
  // A space before %: French, German, Spanish. One before a colon: French alone.
  const share = () => (["fr", "de", "es"].includes(now) ? " %" : "%"), percent = (v) => v + share();
  const colon = (a, b) => a + (now === "fr" ? " : " : ": ") + b;

  const ATTRIBUTES = [["i18nTitle", "title"], ["i18nLabel", "aria-label"], ["i18nDesc", "aria-description"], ["i18nNow", "data-now"]];
  /** The words of index.html (and of elements made with data-i18n) in the language now. */
  function apply(root) {
    root = root || document;
    root.querySelectorAll("[data-i18n]").forEach((e) => {
      const text = t(e.dataset.i18n);
      if (!e.children.length) { if (e.textContent !== text) e.textContent = text; return; }
      // Holding other elements (a line under it, a number): only its first words, before them.
      const first = [...e.childNodes].find((node) => node.nodeType === 3 && node.nodeValue.trim());
      if (first) first.nodeValue = text + " ";
      else e.insertBefore(document.createTextNode(text + " "), e.firstChild);
    });
    for (const [data, attribute] of ATTRIBUTES) {
      const selector = "[data-" + data.replace(/[A-Z]/g, (c) => "-" + c.toLowerCase()) + "]";
      root.querySelectorAll(selector).forEach((e) => e.setAttribute(attribute, t(e.dataset[data])));
    }
    document.querySelectorAll("[data-lang]").forEach((b) => {
      const on = b.dataset.lang === now;
      b.classList.toggle("on", on);
      b.setAttribute("aria-pressed", String(on));
    });
  }
  /** This device's language from now on, kept: every word of the page in it at once. */
  function set(lang) {
    if (!LANGUAGES.includes(lang)) return;
    try { localStorage.setItem(KEY, lang); } catch (e) { /* private browsing: for now only */ }
    if (lang === now) { apply(); return; }
    now = lang;
    document.documentElement.lang = now;
    apply();
    for (const act of listeners) act(now);
  }
  document.documentElement.lang = now;
  apply();
  document.querySelectorAll("[data-lang]").forEach((b) => b.addEventListener("click", () => set(b.dataset.lang)));
  const comma = () => now !== "en"; // whether it has one before the decimals
  /** A number written as in English, "1,234.5", as this language writes it (words.py figures()). */
  function figures(text) {
    if (now === "en") return text;
    let [whole, rest] = text.split(".");
    if (now === "es" && whole.replace("-", "").length === 5) whole = whole.replace(",", ""); // its thousands parted from 10 000 on only
    return whole.replace(/,/g, now === "fr" || now === "hu" ? "\u202f" : ".") + (rest === undefined ? "" : "," + rest);
  }
  const UNITS = { de: ["Nit", "Nits", "Bit"], it: ["nit", "nit", "bit"], hu: ["nit", "nit", "bit"] }; // one, several, bits: after a number
  const unit = (which) => (UNITS[now] || ["nit", "nits", "bits"])[which];
  return { t, n, percent, share, colon, comma, figures, unit, apply, set, now: () => now, onChange: (act) => listeners.push(act), WORDS };
})();
