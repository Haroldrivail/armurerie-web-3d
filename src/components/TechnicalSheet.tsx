import { useId } from 'react';
import {
  ArrowLeft,
  ChevronRight,
  Crosshair,
  FileDown,
  Layers,
  Scale,
  ShieldCheck,
  Star,
  Wrench,
} from 'lucide-react';
import type { ComposantVue, PageDetailArme } from '../types/armurerie';
import { exportArmePdf } from '../services/pdfExport';

interface TechnicalSheetProps {
  arme: PageDetailArme;
  selectedComponent: ComposantVue | null;
  inspectionStack: ComposantVue[];
  isFavorite: boolean;
  canFavorite: boolean;
  onToggleFavorite: () => void;
  onSelectComponent: (comp: ComposantVue | null) => void;
  onHoverComponent: (id: string | null) => void;
  onIsolateComponent: (comp: ComposantVue) => void;
  onReturnToWeapon: () => void;
}

export default function TechnicalSheet({
  arme,
  selectedComponent,
  inspectionStack,
  isFavorite,
  canFavorite,
  onToggleFavorite,
  onSelectComponent,
  onHoverComponent,
  onIsolateComponent,
  onReturnToWeapon,
}: TechnicalSheetProps) {
  const titleId = useId();
  const isolated = inspectionStack.length > 0 ? inspectionStack[inspectionStack.length - 1] : null;
  const activeComp = selectedComponent ?? isolated;

  if (activeComp) {
    const isCurrentlyIsolated = isolated?.identifiant === activeComp.identifiant;

    return (
      <section aria-labelledby={titleId} className="flex flex-col gap-3.5">
        <div className="flex items-start justify-between gap-2 border-b border-[#283140] pb-3">
          <div>
            <div className="flex flex-wrap items-center gap-1.5">
              <span className="rounded border border-amber-400/50 bg-amber-500/15 px-2 py-0.5 text-xs font-semibold text-amber-200 tabular-nums">
                Composant • Niveau {activeComp.niveauProfondeur}
              </span>
              {isCurrentlyIsolated && (
                <span className="rounded border border-cyan-400/50 bg-cyan-500/15 px-2 py-0.5 text-xs font-semibold text-cyan-200">
                  Vue isolée active
                </span>
              )}
            </div>
            <h2 id={titleId} className="mt-1.5 text-base font-bold text-[#f3f5f8]">
              {activeComp.nom}
            </h2>
            <p className="text-xs text-[#c5cdd8]">
              {arme.titre} ({arme.nomCategorie})
            </p>
          </div>

          <button
            type="button"
            onClick={onReturnToWeapon}
            className="inline-flex min-h-[2rem] shrink-0 items-center gap-1.5 rounded-lg border border-[#3e4c63] bg-[#191f29] px-2.5 py-1 text-xs font-medium text-[#f3f5f8] transition hover:border-cyan-400/60 hover:text-cyan-200"
          >
            <ArrowLeft className="h-3.5 w-3.5" aria-hidden="true" />
            Fiche arme
          </button>
        </div>

        <dl className="grid grid-cols-2 gap-3 border-b border-[#283140] pb-3">
          <div>
            <dt className="flex items-center gap-1.5 text-xs font-medium text-[#c5cdd8]">
              <Wrench className="h-3.5 w-3.5 text-cyan-400" aria-hidden="true" />
              Matériau
            </dt>
            <dd className="mt-0.5 text-xs font-semibold text-[#f3f5f8]">{activeComp.materiau}</dd>
          </div>

          <div>
            <dt className="flex items-center gap-1.5 text-xs font-medium text-[#c5cdd8]">
              <Scale className="h-3.5 w-3.5 text-amber-400" aria-hidden="true" />
              Masse
            </dt>
            <dd className="mt-0.5 text-xs font-semibold text-[#f3f5f8] tabular-nums">
              {activeComp.poidsGrammes} g
              {activeComp.poidsCumuleGrammes > activeComp.poidsGrammes && (
                <span className="block text-xs font-normal text-[#c5cdd8]">
                  {activeComp.poidsCumuleGrammes} g cumulés
                </span>
              )}
            </dd>
          </div>
        </dl>

        {activeComp.fonctionTechnique && (
          <div className="border-b border-[#283140] pb-3">
            <h3 className="text-xs font-semibold uppercase tracking-wide text-cyan-300">
              Fonction mécanique
            </h3>
            <p className="mt-1 text-xs leading-relaxed text-[#f3f5f8]">
              {activeComp.fonctionTechnique}
            </p>
          </div>
        )}

        <div className="border-b border-[#283140] pb-3">
          <h3 className="text-xs font-semibold uppercase tracking-wide text-[#c5cdd8]">
            Description technique
          </h3>
          <p className="mt-1 text-xs leading-relaxed text-[#c5cdd8]">
            {activeComp.description || 'Aucune description complémentaire.'}
          </p>
        </div>

        {!isCurrentlyIsolated && (
          <button
            type="button"
            onClick={() => onIsolateComponent(activeComp)}
            className="inline-flex min-h-[2.25rem] w-full items-center justify-center gap-2 rounded-lg bg-cyan-600 px-3 py-1.5 text-xs font-semibold text-white transition hover:bg-cyan-500"
          >
            <Crosshair className="h-4 w-4" aria-hidden="true" />
            Isoler ce composant en 3D
            {activeComp.sousPieces.length > 0 &&
              ` (${activeComp.sousPieces.length} sous-composant${activeComp.sousPieces.length > 1 ? 's' : ''})`}
          </button>
        )}

        {activeComp.sousPieces.length > 0 && (
          <div>
            <h3 className="mb-2 flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wide text-[#c5cdd8] tabular-nums">
              <Layers className="h-3.5 w-3.5 text-cyan-400" aria-hidden="true" />
              Sous-composants ({activeComp.sousPieces.length})
            </h3>
            <ul role="list" className="space-y-1.5">
              {activeComp.sousPieces.map((sc) => (
                <li
                  key={sc.identifiant}
                  onMouseEnter={() => onHoverComponent(sc.identifiant)}
                  onMouseLeave={() => onHoverComponent(null)}
                  className="flex items-center justify-between gap-2 rounded-lg border border-[#283140] bg-[#0c0e12]/70 px-2.5 py-2 transition hover:border-cyan-400/60"
                >
                  <button
                    type="button"
                    onClick={() => onSelectComponent(sc)}
                    className="min-w-0 flex-1 text-left"
                  >
                    <span className="block text-xs font-semibold text-[#f3f5f8]">{sc.nom}</span>
                    <span className="mt-0.5 block text-xs text-[#9aa5b5] tabular-nums">
                      {sc.materiau} • {sc.poidsGrammes} g
                    </span>
                  </button>
                  <button
                    type="button"
                    onClick={() => onIsolateComponent(sc)}
                    className="inline-flex min-h-[1.75rem] shrink-0 items-center gap-1 rounded-md border border-[#3e4c63] bg-[#191f29] px-2 py-0.5 text-xs font-medium text-cyan-200 transition hover:border-cyan-400"
                  >
                    Isoler
                    <ChevronRight className="h-3 w-3" aria-hidden="true" />
                  </button>
                </li>
              ))}
            </ul>
          </div>
        )}
      </section>
    );
  }

  const specs = [
    { label: 'Calibre', value: arme.calibre },
    { label: 'Fabricant', value: arme.fabricant || 'N/C' },
    { label: "Pays d'origine", value: arme.paysOrigine },
    {
      label: 'Introduction',
      value: arme.anneeIntroduction ? String(arme.anneeIntroduction) : 'N/C',
    },
    { label: 'Longueur totale', value: arme.longueurMm ? `${arme.longueurMm} mm` : 'N/C' },
    { label: 'Capacité', value: arme.capaciteChargeur ? `${arme.capaciteChargeur} coups` : 'N/C' },
    { label: 'Portée efficace', value: arme.porteeEfficaceM ? `${arme.porteeEfficaceM} m` : 'N/C' },
    { label: 'Cadence de tir', value: arme.cadenceTirCpm ? `${arme.cadenceTirCpm} cpm` : 'N/C' },
  ];

  return (
    <section aria-labelledby={titleId} className="flex flex-col gap-3.5">
      <div className="flex items-start justify-between gap-2 border-b border-[#283140] pb-3">
        <div>
          <span className="rounded border border-cyan-400/45 bg-cyan-500/15 px-2 py-0.5 text-xs font-semibold text-cyan-200">
            {arme.nomCategorie}
          </span>
          <h2 id={titleId} className="mt-1.5 text-base font-bold text-[#f3f5f8]">
            {arme.titre}
          </h2>
          <p className="text-xs text-[#c5cdd8]">{arme.sousTitre}</p>
        </div>

        <div className="flex items-center gap-1.5">
          {canFavorite && (
            <button
              type="button"
              aria-pressed={isFavorite}
              aria-label={isFavorite ? 'Retirer des favoris' : 'Ajouter aux favoris'}
              title={isFavorite ? 'Retirer des favoris' : 'Ajouter aux favoris'}
              onClick={onToggleFavorite}
              className={`inline-flex min-h-[2rem] min-w-[2rem] items-center justify-center rounded-lg border transition ${
                isFavorite
                  ? 'border-amber-400 bg-amber-500/20 text-amber-300'
                  : 'border-[#3e4c63] bg-[#191f29] text-[#c5cdd8] hover:border-amber-400/50 hover:text-amber-300'
              }`}
            >
              <Star
                aria-hidden="true"
                className={`h-3.5 w-3.5 ${isFavorite ? 'fill-amber-400' : ''}`}
              />
            </button>
          )}
          <button
            type="button"
            onClick={() => exportArmePdf(arme)}
            aria-label="Exporter la fiche technique en PDF"
            title="Exporter la fiche technique en PDF"
            className="inline-flex min-h-[2rem] items-center gap-1.5 rounded-lg border border-[#3e4c63] bg-[#191f29] px-2.5 py-1 text-xs font-medium text-[#f3f5f8] transition hover:border-cyan-400/60 hover:text-cyan-200"
          >
            <FileDown className="h-3.5 w-3.5" aria-hidden="true" />
            PDF
          </button>
        </div>
      </div>

      <dl className="grid grid-cols-2 gap-3 border-b border-[#283140] pb-3 tabular-nums">
        <div>
          <dt className="text-xs text-[#c5cdd8]">Masse composants</dt>
          <dd className="mt-0.5 text-base font-bold text-cyan-300">{arme.poidsTotalGrammes} g</dd>
        </div>
        <div>
          <dt className="text-xs text-[#c5cdd8]">Pièces modélisées</dt>
          <dd className="mt-0.5 text-base font-bold text-amber-300">{arme.nbComposants}</dd>
        </div>
      </dl>

      {arme.systemeFonctionnement && (
        <div className="border-b border-[#283140] pb-3">
          <h3 className="flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wide text-cyan-300">
            <ShieldCheck className="h-3.5 w-3.5" aria-hidden="true" />
            Système de fonctionnement
          </h3>
          <p className="mt-1 text-xs leading-relaxed text-[#f3f5f8]">
            {arme.systemeFonctionnement}
          </p>
        </div>
      )}

      <dl className="grid grid-cols-2 gap-x-3 gap-y-2 border-b border-[#283140] pb-3 tabular-nums">
        {specs.map((sp) => (
          <div key={sp.label}>
            <dt className="text-xs text-[#9aa5b5]">{sp.label}</dt>
            <dd className="mt-0.5 text-xs font-semibold text-[#f3f5f8]">{sp.value}</dd>
          </div>
        ))}
      </dl>

      <div>
        <h3 className="text-xs font-semibold uppercase tracking-wide text-[#c5cdd8]">
          Synthèse technique
        </h3>
        <p className="mt-1 text-xs leading-relaxed text-[#c5cdd8]">{arme.resume}</p>
      </div>
    </section>
  );
}
