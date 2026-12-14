import { Check, Star } from 'lucide-react';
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
    <aside
      aria-label="Catalogue d'armes filtré"
      className="flex h-full flex-col overflow-hidden bg-[#12161d]"
    >
      <div className="flex shrink-0 items-center justify-between border-b border-[#283140] px-3.5 py-2.5 text-xs">
        <h2 className="text-xs font-semibold uppercase tracking-wide text-[#c5cdd8]">
          Catalogue
        </h2>
        <span className="font-mono font-semibold text-cyan-300 tabular-nums">
          {armes.length} fiche{armes.length > 1 ? 's' : ''}
        </span>
      </div>

      <div className="min-h-0 flex-1 overflow-y-auto overscroll-contain p-2.5">
        <ul role="list" className="flex flex-col gap-1.5">
          {armes.map((arme) => {
            const isSelected = arme.identifiant === selectedArmeId;
            const isFav = favoriteIds.includes(arme.identifiant);
            return (
              <li key={arme.identifiant}>
                <article
                  className={`relative rounded-lg border transition ${
                    isSelected
                      ? 'border-cyan-400 bg-[#172430]'
                      : 'border-[#283140] bg-[#0c0e12]/70 hover:border-[#3e4c63] hover:bg-[#191f29]'
                  }`}
                >
                  <button
                    type="button"
                    aria-current={isSelected ? 'true' : undefined}
                    onClick={() => onSelectArme(arme.identifiant)}
                    className="w-full rounded-lg px-3 py-2 text-left"
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-xs font-semibold text-cyan-300">
                        {arme.nomCategorie}
                      </span>
                      <span className="inline-flex items-center gap-1">
                        {isFav && (
                          <Star
                            aria-label="Favori"
                            className="h-3.5 w-3.5 fill-amber-400 text-amber-400"
                          />
                        )}
                        {isSelected && (
                          <span className="inline-flex items-center gap-0.5 rounded bg-cyan-500/20 px-1.5 py-0.5 text-xs font-semibold text-cyan-200">
                            <Check className="h-3 w-3" aria-hidden="true" />
                            Actif
                          </span>
                        )}
                      </span>
                    </div>
                    <h3 className="mt-0.5 text-sm font-bold text-[#f3f5f8]">{arme.titre}</h3>
                    <p className="text-xs text-[#c5cdd8]">{arme.calibre}</p>
                    <div className="mt-1.5 flex flex-wrap items-center justify-between gap-1 text-xs text-[#9aa5b5] tabular-nums">
                      <span>{arme.paysOrigine}</span>
                      <span>
                        {arme.nbComposants} p. • {arme.poidsTotalGrammes} g
                      </span>
                    </div>
                  </button>
                </article>
              </li>
            );
          })}
        </ul>

        {armes.length === 0 && (
          <div className="rounded-lg border border-dashed border-[#3e4c63] bg-[#0c0e12] p-5 text-center text-xs text-[#c5cdd8]">
            Aucune arme ne correspond aux critères sélectionnés.
          </div>
        )}
      </div>
    </aside>
  );
}
