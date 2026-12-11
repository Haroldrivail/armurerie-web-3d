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
  const isolated = inspectionStack.length > 0 ? inspectionStack[inspectionStack.length - 1] : null;
  const activeComp = selectedComponent ?? isolated;

  if (activeComp) {
    const isCurrentlyIsolated = isolated?.identifiant === activeComp.identifiant;

    return (
      <aside className="flex flex-col gap-4 rounded-xl border border-slate-800 bg-slate-900/80 p-4">
        <div className="flex items-start justify-between gap-2 border-b border-slate-800 pb-3">
          <div>
            <div className="flex flex-wrap items-center gap-1.5">
              <span className="rounded bg-amber-500/20 px-2 py-0.5 text-[11px] font-semibold text-amber-300 ring-1 ring-amber-500/40">
                Composant • Niveau {activeComp.niveauProfondeur}
              </span>
              {isCurrentlyIsolated && (
                <span className="rounded bg-cyan-500/20 px-2 py-0.5 text-[11px] font-semibold text-cyan-300 ring-1 ring-cyan-500/40">
                  Vue isolée active
                </span>
              )}
            </div>
            <h3 className="mt-2 text-lg font-bold text-slate-100">{activeComp.nom}</h3>
            <p className="text-xs text-slate-400">
              {arme.titre} ({arme.nomCategorie})
            </p>
          </div>

          <button
            type="button"
            onClick={onReturnToWeapon}
            className="inline-flex items-center gap-1 rounded-lg border border-slate-700 bg-slate-800 px-2.5 py-1.5 text-xs text-slate-300 hover:border-cyan-500/50 hover:text-cyan-300"
          >
            <ArrowLeft className="h-3.5 w-3.5" />
            Fiche arme
          </button>
        </div>

        {/* Caractéristiques clés du composant */}
        <div className="grid grid-cols-2 gap-2.5">
          <div className="rounded-lg border border-slate-800 bg-slate-950/70 p-3">
            <div className="flex items-center gap-1.5 text-[11px] text-slate-400">
              <Wrench className="h-3.5 w-3.5 text-cyan-400" />
              Matériau
            </div>
            <div className="mt-1 text-sm font-semibold text-slate-100">{activeComp.materiau}</div>
          </div>

          <div className="rounded-lg border border-slate-800 bg-slate-950/70 p-3">
            <div className="flex items-center gap-1.5 text-[11px] text-slate-400">
              <Scale className="h-3.5 w-3.5 text-amber-400" />
              Masse
            </div>
            <div className="mt-1 text-sm font-semibold text-slate-100">
              {activeComp.poidsGrammes} g
              {activeComp.poidsCumuleGrammes > activeComp.poidsGrammes && (
                <span className="ml-1 text-xs font-normal text-slate-400">
                  ({activeComp.poidsCumuleGrammes} g cumulés)
                </span>
              )}
            </div>
          </div>
        </div>

        {activeComp.fonctionTechnique && (
          <div className="rounded-lg border border-slate-800 bg-slate-950/60 p-3">
            <div className="text-[11px] font-semibold uppercase tracking-wide text-cyan-400">
              Fonction mécanique
            </div>
            <p className="mt-1 text-xs leading-relaxed text-slate-200">
              {activeComp.fonctionTechnique}
            </p>
          </div>
        )}

        <div className="rounded-lg border border-slate-800 bg-slate-950/60 p-3">
          <div className="text-[11px] font-semibold uppercase tracking-wide text-slate-400">
            Description détaillée
          </div>
          <p className="mt-1 text-xs leading-relaxed text-slate-300">
            {activeComp.description || 'Aucune description complémentaire.'}
          </p>
        </div>

        {/* Bouton d'isolation récursive */}
        {!isCurrentlyIsolated && (
          <button
            type="button"
            onClick={() => onIsolateComponent(activeComp)}
            className="inline-flex w-full items-center justify-center gap-2 rounded-lg bg-cyan-600 px-3 py-2 text-xs font-semibold text-white transition hover:bg-cyan-500"
          >
            <Crosshair className="h-4 w-4" />
            Isoler ce composant seul en 3D
            {activeComp.sousPieces.length > 0 &&
              ` (${activeComp.sousPieces.length} sous-composant${activeComp.sousPieces.length > 1 ? 's' : ''})`}
          </button>
        )}

        {/* Sous-composants directs cliquables */}
        {activeComp.sousPieces.length > 0 && (
          <div>
            <h4 className="mb-2 flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wide text-slate-300">
              <Layers className="h-3.5 w-3.5 text-cyan-400" />
              Sous-composants ({activeComp.sousPieces.length})
            </h4>
            <div className="space-y-2">
              {activeComp.sousPieces.map((sc) => (
                <div
                  key={sc.identifiant}
                  onMouseEnter={() => onHoverComponent(sc.identifiant)}
                  onMouseLeave={() => onHoverComponent(null)}
                  onClick={() => onSelectComponent(sc)}
                  className="flex cursor-pointer items-center justify-between gap-2 rounded-lg border border-slate-800 bg-slate-950/80 p-2.5 transition hover:border-cyan-500/60"
                >
                  <div className="min-w-0">
                    <div className="truncate text-xs font-semibold text-slate-100">{sc.nom}</div>
                    <div className="truncate text-[11px] text-slate-400">
                      {sc.materiau} • {sc.poidsGrammes} g
                    </div>
                  </div>
                  <button
                    type="button"
                    onClick={(e) => {
                      e.stopPropagation();
                      onIsolateComponent(sc);
                    }}
                    className="inline-flex shrink-0 items-center gap-1 rounded border border-slate-700 bg-slate-800 px-2 py-1 text-[11px] text-cyan-300 hover:border-cyan-400"
                  >
                    Isoler
                    <ChevronRight className="h-3 w-3" />
                  </button>
                </div>
              ))}
            </div>
          </div>
        )}
      </aside>
    );
  }

  // Mode Arme complète
  const specs = [
    { label: 'Calibre', value: arme.calibre },
    { label: 'Fabricant', value: arme.fabricant || 'N/C' },
    { label: 'Pays d\'origine', value: arme.paysOrigine },
    { label: 'Introduction', value: arme.anneeIntroduction ? String(arme.anneeIntroduction) : 'N/C' },
    { label: 'Longueur totale', value: arme.longueurMm ? `${arme.longueurMm} mm` : 'N/C' },
    { label: 'Capacité', value: arme.capaciteChargeur ? `${arme.capaciteChargeur} coups` : 'N/C' },
    { label: 'Portée efficace', value: arme.porteeEfficaceM ? `${arme.porteeEfficaceM} m` : 'N/C' },
    { label: 'Cadence de tir', value: arme.cadenceTirCpm ? `${arme.cadenceTirCpm} cpm` : 'N/C' },
  ];

  return (
    <aside className="flex flex-col gap-4 rounded-xl border border-slate-800 bg-slate-900/80 p-4">
      <div className="flex items-start justify-between gap-2 border-b border-slate-800 pb-3">
        <div>
          <span className="rounded bg-cyan-500/20 px-2 py-0.5 text-[11px] font-semibold text-cyan-300 ring-1 ring-cyan-500/40">
            {arme.nomCategorie}
          </span>
          <h3 className="mt-2 text-lg font-bold text-slate-100">{arme.titre}</h3>
          <p className="text-xs text-slate-400">{arme.sousTitre}</p>
        </div>

        <div className="flex items-center gap-1.5">
          {canFavorite && (
            <button
              type="button"
              onClick={onToggleFavorite}
              title={isFavorite ? 'Retirer des favoris' : 'Ajouter aux favoris'}
              className={`rounded-lg border p-2 transition ${
                isFavorite
                  ? 'border-amber-500/60 bg-amber-500/15 text-amber-300'
                  : 'border-slate-700 bg-slate-800 text-slate-400 hover:text-amber-300'
              }`}
            >
              <Star className={`h-4 w-4 ${isFavorite ? 'fill-amber-400' : ''}`} />
            </button>
          )}
          <button
            type="button"
            onClick={() => exportArmePdf(arme)}
            title="Exporter la fiche technique en PDF"
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-700 bg-slate-800 px-2.5 py-2 text-xs font-medium text-slate-200 hover:border-cyan-500/60 hover:text-cyan-300"
          >
            <FileDown className="h-4 w-4" />
            PDF
          </button>
        </div>
      </div>

      <div className="grid grid-cols-2 gap-2">
        <div className="rounded-lg border border-slate-800 bg-slate-950/70 p-2.5 text-center">
          <div className="text-[11px] text-slate-400">Masse composants</div>
          <div className="text-base font-bold text-cyan-400">{arme.poidsTotalGrammes} g</div>
        </div>
        <div className="rounded-lg border border-slate-800 bg-slate-950/70 p-2.5 text-center">
          <div className="text-[11px] text-slate-400">Pièces modélisées</div>
          <div className="text-base font-bold text-amber-400">{arme.nbComposants}</div>
        </div>
      </div>

      {arme.systemeFonctionnement && (
        <div className="rounded-lg border border-slate-800 bg-slate-950/60 p-3">
          <div className="flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-wide text-cyan-400">
            <ShieldCheck className="h-3.5 w-3.5" />
            Système de fonctionnement
          </div>
          <p className="mt-1 text-xs leading-relaxed text-slate-200">{arme.systemeFonctionnement}</p>
        </div>
      )}

      <div className="grid grid-cols-2 gap-x-3 gap-y-2 rounded-lg border border-slate-800 bg-slate-950/60 p-3">
        {specs.map((sp) => (
          <div key={sp.label}>
            <div className="text-[10px] uppercase tracking-wide text-slate-500">{sp.label}</div>
            <div className="truncate text-xs font-medium text-slate-200">{sp.value}</div>
          </div>
        ))}
      </div>

      <div className="rounded-lg border border-slate-800 bg-slate-950/60 p-3">
        <div className="text-[11px] font-semibold uppercase tracking-wide text-slate-400">
          Synthèse encyclopédique
        </div>
        <p className="mt-1 text-xs leading-relaxed text-slate-300">{arme.resume}</p>
      </div>

      <p className="text-[11px] text-slate-400">
        Cliquez sur une pièce dans la vue 3D ou dans l&apos;arborescence pour afficher sa fiche technique et l&apos;isoler.
      </p>
    </aside>
  );
}
