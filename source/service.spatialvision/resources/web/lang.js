/* The page's own words, in English (the default) and in French, and the language of this device.
 *
 * Until one is chosen on this device (Settings, « Interface », « Language »), the page speaks English; the
 * browser's language plays no part. The choice is kept on this device; Kodi's own setting « Language » is
 * another one, which the page neither follows nor changes.
 *
 * In index.html: data-i18n="key" for the text of an element (its first words only, when it holds other
 * elements), data-i18n-title, data-i18n-label (aria-label), data-i18n-desc (aria-description) and
 * data-i18n-now (data-now, style.css's « en cours ») for its attributes. app.js asks Lang.t(key) for the
 * rest, and Lang.onChange() tells it when the language changes. Kodi's words come in both languages from
 * Kodi itself (web.fixed_words): app.js localize() takes those of the language chosen.
 */
"use strict";
const Lang = (function () {
  const WORDS = {
    en: {
      speaker_layout: "Speaker layout",
      settings: "Settings",
      full_screen: "Full screen",
      close: "Close",
      view_default_title: "Back to the starting view",
      view_default: "Default",
      view_front: "Front",
      view_top: "Top",
      view_side: "Side",
      lock_room: "Lock the room",
      room_locked: "Room locked: press to turn it by hand",
      room_unlocked: "Room unlocked: press to lock it",
      room_display: "Room display",
      scene_3d: "3D scene",
      heatmap: "Heatmap",
      objects: "Objects",
      all: "All",
      all_title: "List all the objects heard now",
      fold: "Expand or collapse the list",
      tab_scene: "Scene",
      tab_heat: "Heatmap",
      tab_page: "Interface",
      tab_window: "Window",
      tab_audio: "Audio",
      shared: "Shared by the web page and the main display",
      device_only: "This device only",
      heat_synced: "Synced with the main display",
      heat_own: "Customised on this device",
      heat_resync: "Resync",
      heat_resync_title: "Use the main display's choices again",
      heat_all: "Apply everywhere",
      heat_all_title: "Give these choices to the main display and the other devices",
      hold: "Hold to confirm",
      heat_note: "Replaces the objects and the speakers with a heatmap of the sound.",
      heat_show: "Show the heatmap",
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
      room: "Room",
      black_background: "Black background",
      meters: "Level meters",
      notches: "Scale marks",
      notches_under: "Every 10 dB",
      peaks: "Peak hold",
      peaks_under: "Bright line and shadow",
      // the play bar under the room (app.js play…)
      playback: "Playback",
      play_bar: "Playback bar",
      play_bar_under: "Pause, resume, skip forward or back",
      play: "Play",
      pause: "Pause",
      back_10: "Back 10 seconds",
      forward_10: "Forward 10 seconds",
      position: "Position in the video",
      full_parts: "Full screen: items shown",
      full_meters: "Full screen: level meters",
      channel_names: "Channel names",
      size: "Size",
      window_scope: "3D view shown on the main display",
      display: "Display",
      main_too: "Also show on the main display",
      cast_show: "Show on the main display",
      cast_hide: "Remove from the main display",
      cast_shown: "View shown on the main display",
      cast_hidden: "View removed from the main display",
      remember: "Remember the last choice",
      remember_under: "Keeps the 3D view shown or hidden from one video to the next",
      leave_full: "Exit full screen",
      // what may stay over the room in full screen (app.js PARTS)
      part_mode: "3D scene or heatmap",
      part_meters: "Level meters",
      part_format: "Audio format",
      part_channels: "Objects and channels",
      part_film: "Title and time",
      part_views: "View buttons",
      part_list: "Object list",
      connecting: "Connecting to Kodi…",
      idle: "Waiting for playback",
      preparing: "Preparing…",
      paused: "paused",
      late: "lagging",
      in_sync: "in sync",
      // the list of objects
      object_n: "Object %d",
      static_objects: "Static objects",
      moving_objects: "Moving objects",
      n_static: "%d static",
      n_moving: "%d moving",
      n_shown: "%d shown",
      no_static: "No static objects right now",
      no_objects: "No objects right now",
      at_front: "front",
      at_rear: "rear",
      at_left: "left",
      at_right: "right",
      at_middle: "middle",
      at_ceiling: "ceiling",
      at_ear: "ear height",
      at_mid: "mid-height",
      // full screen
      safari_bar: "To hide Safari's bar as well: Share → Add to Home Screen, then open the page from its icon.",
      tap_settings: "Tap anywhere to show the settings",
      click_settings: "Click the room to show the settings",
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
    },
    fr: {
      speaker_layout: "Disposition des enceintes",
      settings: "Paramètres",
      full_screen: "Plein écran",
      close: "Fermer",
      view_default_title: "Revenir à la vue de départ",
      view_default: "Par défaut",
      view_front: "Face",
      view_top: "Dessus",
      view_side: "Côté",
      lock_room: "Verrouiller la pièce",
      room_locked: "Pièce verrouillée : touchez pour pouvoir la tourner à la main",
      room_unlocked: "Pièce libre : touchez pour la verrouiller",
      room_display: "Affichage de la pièce",
      scene_3d: "Scène 3D",
      heatmap: "Heatmap",
      objects: "Objets",
      all: "Tous",
      all_title: "Lister tous les objets en cours",
      fold: "Ouvrir ou fermer la liste",
      tab_scene: "Scène",
      tab_heat: "Heatmap",
      tab_page: "Interface",
      tab_window: "Fenêtre",
      tab_audio: "Audio",
      shared: "Commun à la page web et à la source principale",
      device_only: "Propre à cet appareil",
      heat_synced: "Synchronisé avec la source principale",
      heat_own: "Personnalisé sur cet appareil",
      heat_resync: "Resynchroniser",
      heat_resync_title: "Reprendre les choix de la source principale",
      heat_all: "Appliquer partout",
      heat_all_title: "Donner ces choix à la source principale et aux autres appareils",
      hold: "Maintenir pour confirmer",
      heat_note: "La heatmap remplace les objets et les enceintes par une carte de chaleur du son.",
      heat_show: "Afficher la heatmap",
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
      room: "Pièce",
      black_background: "Fond noir",
      meters: "Égaliseur",
      notches: "Crans",
      notches_under: "Tous les 10 dB",
      peaks: "Maintien des crêtes",
      peaks_under: "Trait lumineux et ombre",
      playback: "Lecture",
      play_bar: "Barre de lecture",
      play_bar_under: "Mettre en pause, reprendre, avancer ou reculer",
      play: "Lecture",
      pause: "Pause",
      back_10: "Reculer de 10 secondes",
      forward_10: "Avancer de 10 secondes",
      position: "Position dans la vidéo",
      full_parts: "Plein écran : éléments affichés",
      full_meters: "Plein écran : égaliseur",
      channel_names: "Noms des canaux",
      size: "Taille",
      window_scope: "Vue 3D affichée sur la source principale",
      display: "Affichage",
      main_too: "Afficher aussi sur la source principale",
      cast_show: "Afficher sur la source principale",
      cast_hide: "Retirer de la source principale",
      cast_shown: "Vue affichée sur la source principale",
      cast_hidden: "Vue retirée de la source principale",
      remember: "Se souvenir du dernier choix",
      remember_under: "Garde la vue 3D affichée ou masquée d'une vidéo à l'autre",
      leave_full: "Quitter le plein écran",
      part_mode: "Scène 3D ou Heatmap",
      part_meters: "Égaliseur",
      part_format: "Format audio",
      part_channels: "Objets et canaux",
      part_film: "Titre et minutage",
      part_views: "Boutons de vue",
      part_list: "Liste des objets",
      connecting: "Connexion à Kodi…",
      idle: "En attente",
      preparing: "Préparation…",
      paused: "en pause",
      late: "en retard",
      in_sync: "synchro OK",
      object_n: "Objet %d",
      static_objects: "Objets statiques",
      moving_objects: "Objets dynamiques",
      n_static: ["%d statique", "%d statiques"],
      n_moving: ["%d dynamique", "%d dynamiques"],
      n_shown: ["%d affiché", "%d affichés"],
      no_static: "Aucun objet statique en ce moment",
      no_objects: "Aucun objet en ce moment",
      at_front: "avant",
      at_rear: "arrière",
      at_left: "gauche",
      at_right: "droite",
      at_middle: "milieu",
      at_ceiling: "plafond",
      at_ear: "oreille",
      at_mid: "mi-hauteur",
      safari_bar: "Pour cacher aussi la barre de Safari : Partager → « Sur l'écran d'accueil », puis ouvrez la page avec son icône.",
      tap_settings: "Touchez l'écran pour afficher les paramètres",
      click_settings: "Cliquez sur la pièce pour afficher les paramètres",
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
    },
  };
  const LANGUAGES = ["en", "fr"], KEY = "spatialvision.language";
  function saved() {
    try { const k = localStorage.getItem(KEY); return LANGUAGES.includes(k) ? k : null; } catch (e) { return null; }
  }
  let now = saved() || "en";  // English until one is chosen on this device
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
  /** "%d" of `key` with that number, its plural if it has one: French from 2 on, English but for 1. */
  function n(key, count) {
    let text = WORDS[now][key];
    if (text === undefined) text = WORDS.en[key];
    if (Array.isArray(text)) text = text[(now === "fr" ? count > 1 : count !== 1) ? 1 : 0];
    return String(text).replace("%d", String(count));
  }
  // French typography: a space before % and :, English none.
  const percent = (v) => v + (now === "fr" ? " %" : "%");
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
  return { t, n, percent, colon, apply, set, now: () => now, onChange: (act) => listeners.push(act), WORDS };
})();
