/* ui/init.js — amorçage — DOIT être chargé EN DERNIER (il appelle les autres)
   ─────────────────────────────────────────────────────────────
   Sorti de wing_ui.js lors du découpage du JS par onglet.
   ⚠️ PORTÉE GLOBALE : ces fichiers sont des <script> CLASSIQUES,
      jamais des modules ES — une quarantaine de gestionnaires
      inline du balisage (onclick=…) en dépendent.
   ⚠️ ORDRE DE CHARGEMENT IMPOSÉ : core en premier, init en
      dernier. Voir l'ordre des <script defer> dans wing_ui.html. */

// ── Init ──────────────────────────────────────────────────────────────
//
// ⚠️ On ATTEND que les catalogues i18n soient chargés (window.I18N_PRET, posé
// par ui/i18n.js) AVANT le premier rendu : sinon les libellés dynamiques
// (bridgeBtn, wingBtn…) sortiraient en clé brute le temps du fetch, puis
// sauteraient à leur texte au tour de poll() suivant. I18N_PRET encaisse déjà
// l'échec réseau — si le catalogue ne charge pas, le français du balisage
// reste, et on amorce quand même.
I18N_PRET.then(demarrerInterface);

// ⚠️ RÉFÉRENCE AU NIVEAU SUPÉRIEUR, pas un appel : un minuteur dont la cible a
// été supprimée (`setInterval(pollOscIn, 1000)` resté après la disparition de
// `pollOscIn` — panne du build 144) lève un ReferenceError ici, que le contrôle
// test_js_execute attrape en exécutant le script. Les `setInterval` réels, eux,
// vivent DANS demarrerInterface (donc après I18N_PRET) : `poll()` ne doit
// JAMAIS tourner avant que le catalogue soit chargé, sinon `t()` rend la clé
// brute (« ui.bridge.bouton.demarrer », plus longue que le libellé) comme texte
// de bouton → les gros boutons enflent puis rétrécissent au chargement.
void [poll, pollDMX];

// ── Fermer l'onglet ne coupe PAS Wing Bridge ─────────────────────────────────
//
// 🎯 Décision de l'auteur (v1.2.0) : seul « ⏻ Quitter » éteint l'app. Le signal de
// fermeture envoyé par la page (requête sur pagehide) n'est pas fiable — Safari
// le perd — et il risquait de couper l'app en plein show (F5, onglet ralenti).
// Aucun écouteur de fermeture de page : pas de boîte « quitter la page ? ».
// L'encart de l'onglet Bridge (ui.bridge.vie.encart) l'explique.

function demarrerInterface() {
  window.__WING_VIVANT = true;   // l'init a démarré : la surveillance de wing_ui.html se tait
  appliquerLangue(LANG);   // pose la langue + traduit le DOM statique
  initHelp();
  construireAide();   // la page Aide, bâtie depuis ui/aides.js
  // ⚠️ UN ÉCHEC DE CHARGEMENT NE DOIT PAS LAISSER L'ÉCRAN VIDE.
  //
  // `loadProfile()` remplit les tables des touches, des faders, des roues et
  // des raccourcis. Si son `await api(...)` échoue (hoquet réseau au démarrage,
  // serveur pas encore prêt), la promesse était rejetée EN SILENCE : les tables
  // restaient vides et l'utilisateur croyait ses réglages disparus.
  //
  // Signalé deux fois — « les options de personnalisation ne sont plus là »,
  // puis « il n'y a pas de raccourcis clavier » — sans reproduction possible,
  // parce que le code est correct : c'est le cas d'ÉCHEC qui n'était pas traité.
  // On réessaie, et on le DIT.
  (async function demarrer() {
    for (let essai = 1; essai <= 3; essai++) {
      try {
        await loadProfile();
        await loadProfiles();
        return;
      } catch (e) {
        if (essai === 3) {
          const j = document.getElementById("logbox");
          if (j) j.innerHTML = tHtml("ui.init.profil_echec", { erreur: e.message })
            + j.innerHTML;
          console.error("profile load failed", e);   // console développeur uniquement
          return;
        }
        await new Promise(r => setTimeout(r, 400 * essai));
      }
    }
  })();
  loadAttrs();
  loadKeywords();
  loadFaderFuncs();
  shcutsRafraichir();
  poll();

  // ── Les deux minuteurs de l'interface ──────────────────────────────────────
  // Démarrés ICI, après I18N_PRET : leur premier tour voit un catalogue chargé.
  // Regroupés, on voit d'un coup d'œil TOUT ce qui tourne en boucle dans la page.
  setInterval(poll, 400);     // état de la chaîne (wing, OSC, sonde, journal)
  setInterval(pollDMX, 300);  // aperçu DMX — ne fait rien hors onglet Paramètres
}
