import { FilterX, Search, Star } from 'lucide-react';
import type { FilterState, MenuItem } from '../types/armurerie';

interface FilterBarProps {
  categories: MenuItem[];
  totalArmes: number;
  filters: FilterState;
  facets: { calibres: string[]; fabricants: string[]; pays: string[] };
  canFilterFavorites: boolean;
  onChange: (next: FilterState) => void;
  onReset: () => void;
}

export default function FilterBar({
  categories,
  totalArmes,
  filters,
  facets,
  canFilterFavorites,
  onChange,
  onReset,
}: FilterBarProps) {
  const hasActiveFilter =
    filters.categorie !== 'all' ||
    filters.calibre !== 'all' ||
    filters.fabricant !== 'all' ||
    filters.pays !== 'all' ||
    filters.search.trim() !== '' ||
    filters.onlyFavorites;

  return (
    <section className="border-b border-slate-800 bg-slate-900/60 px-4 py-3 sm:px-6">
      {/* Catégories avec compteurs (F-01) */}
      <div className="flex flex-wrap items-center gap-2">
        <button
          type="button"
          onClick={() => onChange({ ...filters, categorie: 'all' })}
          className={`rounded-full border px-3 py-1 text-xs font-medium transition ${
            filters.categorie === 'all'
              ? 'border-cyan-500 bg-cyan-600 text-white shadow-sm'
              : 'border-slate-700 bg-slate-800/80 text-slate-300 hover:border-slate-500'
          }`}
        >
          Toutes ({totalArmes})
        </button>

        {categories.map((cat) => (
          <button
            key={cat.slug}
            type="button"
            title={cat.description}
            onClick={() => onChange({ ...filters, categorie: cat.slug })}
            className={`rounded-full border px-3 py-1 text-xs font-medium transition ${
              filters.categorie === cat.slug
                ? 'border-cyan-500 bg-cyan-600 text-white shadow-sm'
                : 'border-slate-700 bg-slate-800/80 text-slate-300 hover:border-slate-500'
            }`}
          >
            {cat.libelle} ({cat.nbArmes})
          </button>
        ))}
      </div>

      {/* Recherche multi-critères (F-06) */}
      <div className="mt-3 grid grid-cols-1 gap-2 sm:grid-cols-2 lg:grid-cols-5">
        <div className="relative lg:col-span-2">
          <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
          <input
            type="search"
            value={filters.search}
            onChange={(e) => onChange({ ...filters, search: e.target.value })}
            placeholder="Rechercher par nom, calibre, fabricant, composant..."
            className="w-full rounded-lg border border-slate-700 bg-slate-950 py-1.5 pl-9 pr-3 text-xs text-slate-100 placeholder-slate-500 focus:border-cyan-500 focus:outline-none"
          />
        </div>

        <select
          aria-label="Filtrer par calibre"
          value={filters.calibre}
          onChange={(e) => onChange({ ...filters, calibre: e.target.value })}
          className="rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-xs text-slate-200 focus:border-cyan-500 focus:outline-none"
        >
          <option value="all">Tous les calibres</option>
          {facets.calibres.map((cal) => (
            <option key={cal} value={cal}>
              {cal}
            </option>
          ))}
        </select>

        <select
          aria-label="Filtrer par fabricant"
          value={filters.fabricant}
          onChange={(e) => onChange({ ...filters, fabricant: e.target.value })}
          className="rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-xs text-slate-200 focus:border-cyan-500 focus:outline-none"
        >
          <option value="all">Tous les fabricants</option>
          {facets.fabricants.map((fab) => (
            <option key={fab} value={fab}>
              {fab}
            </option>
          ))}
        </select>

        <div className="flex items-center gap-2">
          <select
            aria-label="Filtrer par pays"
            value={filters.pays}
            onChange={(e) => onChange({ ...filters, pays: e.target.value })}
            className="min-w-0 flex-1 rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-xs text-slate-200 focus:border-cyan-500 focus:outline-none"
          >
            <option value="all">Tous les pays</option>
            {facets.pays.map((p) => (
              <option key={p} value={p}>
                {p}
              </option>
            ))}
          </select>

          {canFilterFavorites && (
            <button
              type="button"
              onClick={() => onChange({ ...filters, onlyFavorites: !filters.onlyFavorites })}
              title="Afficher uniquement les favoris"
              className={`rounded-lg border p-1.5 transition ${
                filters.onlyFavorites
                  ? 'border-amber-500/70 bg-amber-500/20 text-amber-300'
                  : 'border-slate-700 bg-slate-950 text-slate-400 hover:text-amber-300'
              }`}
            >
              <Star className={`h-4 w-4 ${filters.onlyFavorites ? 'fill-amber-400' : ''}`} />
            </button>
          )}

          {hasActiveFilter && (
            <button
              type="button"
              onClick={onReset}
              title="Réinitialiser les filtres"
              className="rounded-lg border border-slate-700 bg-slate-800 p-1.5 text-slate-300 hover:border-rose-500/50 hover:text-rose-300"
            >
              <FilterX className="h-4 w-4" />
            </button>
          )}
        </div>
      </div>
    </section>
  );
}
