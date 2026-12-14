import { useId, useState } from 'react';
import { FilterX, Search, SlidersHorizontal, Star, X } from 'lucide-react';
import type { FilterState, MenuItem } from '../types/armurerie';

interface FilterBarProps {
  categories: MenuItem[];
  totalArmes: number;
  filters: FilterState;
  facets: { calibres: string[]; fabricants: string[]; pays: string[] };
  filteredCount?: number;
  canFilterFavorites: boolean;
  onChange: (next: FilterState) => void;
  onReset: () => void;
}

export default function FilterBar({
  categories,
  totalArmes,
  filters,
  facets,
  filteredCount,
  canFilterFavorites,
  onChange,
  onReset,
}: FilterBarProps) {
  const searchId = useId();
  const calId = useId();
  const fabId = useId();
  const paysId = useId();
  const trayId = useId();
  const [facetsOpen, setFacetsOpen] = useState(false);

  const activeFacetCount =
    (filters.calibre !== 'all' ? 1 : 0) +
    (filters.fabricant !== 'all' ? 1 : 0) +
    (filters.pays !== 'all' ? 1 : 0) +
    (filters.onlyFavorites ? 1 : 0);

  const hasActiveFilter =
    filters.categorie !== 'all' ||
    filters.search.trim() !== '' ||
    activeFacetCount > 0;

  return (
    <div
      role="search"
      aria-label="Filtrage et recherche du catalogue"
      className="shrink-0 border-b border-[#283140] bg-[#12161d] px-3 py-2 sm:px-5"
    >
      {/* Ligne unique ultra-compacte : Catégories défilables + Recherche + Tiroir facettes */}
      <div className="flex flex-wrap items-center justify-between gap-2.5 lg:flex-nowrap">
        <div
          role="group"
          aria-label="Catégories d'armes"
          className="flex min-w-0 flex-1 items-center gap-1.5 overflow-x-auto py-0.5 [scrollbar-width:none] [&::-webkit-scrollbar]:hidden"
        >
          <button
            type="button"
            aria-pressed={filters.categorie === 'all'}
            onClick={() => onChange({ ...filters, categorie: 'all' })}
            className={`min-h-[1.875rem] shrink-0 rounded-md border px-2.5 py-1 text-xs font-semibold tabular-nums transition ${
              filters.categorie === 'all'
                ? 'border-cyan-400 bg-cyan-600 text-white'
                : 'border-[#3e4c63] bg-[#191f29] text-[#c5cdd8] hover:border-cyan-400/50 hover:text-white'
            }`}
          >
            Toutes ({totalArmes})
          </button>

          {categories.map((cat) => {
            const active = filters.categorie === cat.slug;
            return (
              <button
                key={cat.slug}
                type="button"
                aria-pressed={active}
                title={cat.description}
                onClick={() => onChange({ ...filters, categorie: cat.slug })}
                className={`min-h-[1.875rem] shrink-0 rounded-md border px-2.5 py-1 text-xs font-medium tabular-nums transition ${
                  active
                    ? 'border-cyan-400 bg-cyan-600 text-white'
                    : 'border-[#3e4c63] bg-[#191f29] text-[#c5cdd8] hover:border-cyan-400/50 hover:text-white'
                }`}
              >
                {cat.libelle} ({cat.nbArmes})
              </button>
            );
          })}
        </div>

        <div className="flex w-full items-center gap-1.5 lg:w-auto lg:shrink-0">
          <div className="relative min-w-0 flex-1 lg:w-64 xl:w-72">
            <label htmlFor={searchId} className="sr-only">
              Rechercher dans le catalogue
            </label>
            <Search
              aria-hidden="true"
              className="pointer-events-none absolute left-2.5 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-[#9aa5b5]"
            />
            <input
              id={searchId}
              name="q"
              type="search"
              autoComplete="off"
              autoCorrect="off"
              autoCapitalize="none"
              spellCheck={false}
              value={filters.search}
              onChange={(e) => onChange({ ...filters, search: e.target.value })}
              placeholder="Rechercher arme, calibre, pièce..."
              className="min-h-[2rem] w-full rounded-lg border border-[#3e4c63] bg-[#0c0e12] py-1 pl-8 pr-2.5 text-xs text-[#f3f5f8] placeholder-[#9aa5b5] transition hover:border-cyan-500/40"
            />
          </div>

          <button
            type="button"
            aria-expanded={facetsOpen}
            aria-controls={trayId}
            onClick={() => setFacetsOpen((v) => !v)}
            className={`inline-flex min-h-[2rem] shrink-0 items-center gap-1.5 rounded-lg border px-2.5 py-1 text-xs font-medium transition ${
              facetsOpen || activeFacetCount > 0
                ? 'border-cyan-400/70 bg-cyan-500/15 text-cyan-200'
                : 'border-[#3e4c63] bg-[#191f29] text-[#c5cdd8] hover:text-white'
            }`}
          >
            <SlidersHorizontal className="h-3.5 w-3.5" aria-hidden="true" />
            <span>Filtres</span>
            {activeFacetCount > 0 && (
              <span className="rounded bg-cyan-500 px-1.5 py-0 font-mono text-xs font-bold text-[#0c0e12] tabular-nums">
                {activeFacetCount}
              </span>
            )}
          </button>

          {canFilterFavorites && (
            <button
              type="button"
              aria-pressed={filters.onlyFavorites}
              aria-label="Afficher uniquement les favoris"
              title="Afficher uniquement les favoris"
              onClick={() => onChange({ ...filters, onlyFavorites: !filters.onlyFavorites })}
              className={`inline-flex min-h-[2rem] min-w-[2rem] shrink-0 items-center justify-center rounded-lg border transition ${
                filters.onlyFavorites
                  ? 'border-amber-400 bg-amber-500/20 text-amber-300'
                  : 'border-[#3e4c63] bg-[#191f29] text-[#c5cdd8] hover:text-amber-300'
              }`}
            >
              <Star
                aria-hidden="true"
                className={`h-3.5 w-3.5 ${filters.onlyFavorites ? 'fill-amber-400' : ''}`}
              />
            </button>
          )}

          {hasActiveFilter && (
            <button
              type="button"
              onClick={onReset}
              aria-label="Réinitialiser les filtres"
              title="Réinitialiser les filtres"
              className="inline-flex min-h-[2rem] min-w-[2rem] shrink-0 items-center justify-center rounded-lg border border-[#3e4c63] bg-[#191f29] text-[#f3f5f8] transition hover:border-rose-400/60 hover:text-rose-300"
            >
              <FilterX className="h-3.5 w-3.5" aria-hidden="true" />
            </button>
          )}
        </div>
      </div>

      {/* Tiroir de facettes à la demande (zéro encombrement permanent) */}
      {facetsOpen && (
        <div
          id={trayId}
          className="mt-2 grid grid-cols-1 gap-2 border-t border-[#283140] pt-2 sm:grid-cols-3"
        >
          <div>
            <label htmlFor={calId} className="mb-1 block text-xs font-medium text-[#c5cdd8]">
              Calibre
            </label>
            <select
              id={calId}
              name="calibre"
              value={filters.calibre}
              onChange={(e) => onChange({ ...filters, calibre: e.target.value })}
              className="min-h-[2rem] w-full rounded-lg border border-[#3e4c63] bg-[#0c0e12] px-2.5 py-1 text-xs text-[#f3f5f8]"
            >
              <option value="all">Tous les calibres</option>
              {facets.calibres.map((cal) => (
                <option key={cal} value={cal}>
                  {cal}
                </option>
              ))}
            </select>
          </div>

          <div>
            <label htmlFor={fabId} className="mb-1 block text-xs font-medium text-[#c5cdd8]">
              Fabricant
            </label>
            <select
              id={fabId}
              name="fabricant"
              value={filters.fabricant}
              onChange={(e) => onChange({ ...filters, fabricant: e.target.value })}
              className="min-h-[2rem] w-full rounded-lg border border-[#3e4c63] bg-[#0c0e12] px-2.5 py-1 text-xs text-[#f3f5f8]"
            >
              <option value="all">Tous les fabricants</option>
              {facets.fabricants.map((fab) => (
                <option key={fab} value={fab}>
                  {fab}
                </option>
              ))}
            </select>
          </div>

          <div>
            <label htmlFor={paysId} className="mb-1 block text-xs font-medium text-[#c5cdd8]">
              Pays d&apos;origine
            </label>
            <select
              id={paysId}
              name="pays"
              value={filters.pays}
              onChange={(e) => onChange({ ...filters, pays: e.target.value })}
              className="min-h-[2rem] w-full rounded-lg border border-[#3e4c63] bg-[#0c0e12] px-2.5 py-1 text-xs text-[#f3f5f8]"
            >
              <option value="all">Tous les pays</option>
              {facets.pays.map((p) => (
                <option key={p} value={p}>
                  {p}
                </option>
              ))}
            </select>
          </div>
        </div>
      )}

      {/* Pastilles de rappel des facettes actives lorsque le tiroir est replié */}
      {!facetsOpen && activeFacetCount > 0 && (
        <div className="mt-1.5 flex flex-wrap items-center gap-1.5">
          {filters.calibre !== 'all' && (
            <button
              type="button"
              onClick={() => onChange({ ...filters, calibre: 'all' })}
              className="inline-flex items-center gap-1 rounded border border-cyan-400/45 bg-cyan-500/15 px-2 py-0.5 text-xs text-cyan-200"
            >
              <span>Calibre : {filters.calibre}</span>
              <X className="h-3 w-3" aria-hidden="true" />
            </button>
          )}
          {filters.fabricant !== 'all' && (
            <button
              type="button"
              onClick={() => onChange({ ...filters, fabricant: 'all' })}
              className="inline-flex items-center gap-1 rounded border border-cyan-400/45 bg-cyan-500/15 px-2 py-0.5 text-xs text-cyan-200"
            >
              <span>Fabricant : {filters.fabricant}</span>
              <X className="h-3 w-3" aria-hidden="true" />
            </button>
          )}
          {filters.pays !== 'all' && (
            <button
              type="button"
              onClick={() => onChange({ ...filters, pays: 'all' })}
              className="inline-flex items-center gap-1 rounded border border-cyan-400/45 bg-cyan-500/15 px-2 py-0.5 text-xs text-cyan-200"
            >
              <span>Pays : {filters.pays}</span>
              <X className="h-3 w-3" aria-hidden="true" />
            </button>
          )}
        </div>
      )}

      <p role="status" aria-live="polite" className="sr-only">
        {typeof filteredCount === 'number'
          ? `${filteredCount} arme${filteredCount > 1 ? 's' : ''} affichée${filteredCount > 1 ? 's' : ''}`
          : ''}
      </p>
    </div>
  );
}
