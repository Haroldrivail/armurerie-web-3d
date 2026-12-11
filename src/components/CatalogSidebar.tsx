import { Star } from 'lucide-react';
import type { PageDetailArme } from '../types/armurerie';

interface CatalogSidebarProps {
  armes: PageDetailArme[];
  selectedArmeId: string | null;
  favoriteIds: string[];
  onSelectArme: (id: string) => void;
}

export default function CatalogSidebar({
  armes,
  selectedArmeId,
  favoriteIds,
  onSelectArme,
}: CatalogSidebarProps) {
  return (
    <aside className="flex flex-col gap-2.5 lg:max-h-[calc(100vh-210px)] lg:overflow-y-auto lg:pr-1">
      <div className="flex items-center justify-between px-1 text-xs text-slate-400">
        <span>Catalogue filtré</span>
        <span className="font-mono text-cyan-400">{armes.length} fiche(s)</span>
      </div>

      {armes.map((arme) => {
        const isSelected = arme.identifiant === selectedArmeId;
        const isFav = favoriteIds.includes(arme.identifiant);
        return (
          <button
            key={arme.identifiant}
            type="button"
            onClick={() => onSelectArme(arme.identifiant)}
            className={`w-full rounded-xl border p-3 text-left transition ${
              isSelected
                ? 'border-cyan-500 bg-cyan-950/40 shadow-md ring-1 ring-cyan-500/30'
                : 'border-slate-800 bg-slate-900/70 hover:border-slate-700 hover:bg-slate-800/70'
            }`}
          >
            <div className="flex items-center justify-between gap-2">
              <span className="text-[10px] font-semibold uppercase tracking-wider text-cyan-400">
                {arme.nomCategorie}
              </span>
              {isFav && <Star className="h-3.5 w-3.5 fill-amber-400 text-amber-400" />}
            </div>
            <div className="mt-1 text-sm font-bold text-slate-100">{arme.titre}</div>
            <div className="mt-0.5 truncate text-xs text-slate-400">{arme.sousTitre}</div>
            <div className="mt-2 flex items-center justify-between text-[11px] text-slate-500">
              <span>{arme.paysOrigine}</span>
              <span>
                {arme.nbComposants} pièces • {arme.poidsTotalGrammes} g
              </span>
            </div>
          </button>
        );
      })}

      {armes.length === 0 && (
        <div className="rounded-xl border border-dashed border-slate-800 p-6 text-center text-xs text-slate-400">
          Aucune arme ne correspond à vos critères de filtrage.
        </div>
      )}
    </aside>
  );
}
