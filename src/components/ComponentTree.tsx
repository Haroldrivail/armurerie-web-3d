import { useEffect, useId, useMemo, useState } from 'react';
import {
  ChevronDown,
  ChevronRight,
  ChevronsDownUp,
  ChevronsUpDown,
  Crosshair,
  Layers,
  Pin,
  Search,
  X,
} from 'lucide-react';
import type { ComposantVue } from '../types/armurerie';

interface ComponentTreeProps {
  composants: ComposantVue[];
  totalCount?: number;
  selectedId: string | null;
  hoveredId: string | null;
  isolatedId: string | null;
  onSelect: (comp: ComposantVue) => void;
  onHover: (id: string | null) => void;
  onIsolate: (comp: ComposantVue) => void;
  variant?: 'docked' | 'overlay';
  pinned?: boolean;
  onTogglePin?: () => void;
  onCloseOverlay?: () => void;
}

interface TreeNodeProps {
  comp: ComposantVue;
  selectedId: string | null;
  hoveredId: string | null;
  isolatedId: string | null;
  forceExpandSignal: number;
  searchTerm: string;
  compact: boolean;
  onSelect: (comp: ComposantVue) => void;
  onHover: (id: string | null) => void;
  onIsolate: (comp: ComposantVue) => void;
}

function matchesTreeFilter(comp: ComposantVue, query: string): boolean {
  if (!query) return true;
  const q = query.toLowerCase();
  if (
    comp.nom.toLowerCase().includes(q) ||
    comp.materiau.toLowerCase().includes(q) ||
    comp.nomNoeud3D.toLowerCase().includes(q)
  ) {
    return true;
  }
  return comp.sousPieces.some((sc) => matchesTreeFilter(sc, q));
}

function TreeNode({
  comp,
  selectedId,
  hoveredId,
  isolatedId,
  forceExpandSignal,
  searchTerm,
  compact,
  onSelect,
  onHover,
  onIsolate,
}: TreeNodeProps) {
  const [expanded, setExpanded] = useState(true);
  const isSelected = comp.identifiant === selectedId;
  const isHovered = comp.identifiant === hoveredId;
  const isIsolated = comp.identifiant === isolatedId;
  const hasChildren = comp.sousPieces.length > 0;

  useEffect(() => {
    if (forceExpandSignal > 0) setExpanded(true);
    else if (forceExpandSignal < 0) setExpanded(false);
  }, [forceExpandSignal]);

  useEffect(() => {
    if (isIsolated || isSelected || searchTerm.trim() !== '') {
      setExpanded(true);
    }
  }, [isIsolated, isSelected, searchTerm]);

  const visibleChildren = useMemo(
    () =>
      searchTerm
        ? comp.sousPieces.filter((sc) => matchesTreeFilter(sc, searchTerm))
        : comp.sousPieces,
    [comp.sousPieces, searchTerm],
  );

  return (
    <li>
      <div
        onMouseEnter={() => onHover(comp.identifiant)}
        onMouseLeave={() => onHover(null)}
        className={`group flex items-center justify-between gap-1.5 rounded-lg border transition ${
          compact ? 'px-2 py-1.5' : 'px-2.5 py-1.5'
        } ${
          isIsolated
            ? 'border-amber-400 bg-[#272015] text-amber-100'
            : isSelected
              ? 'border-amber-400/75 bg-[#1b222e] text-[#f3f5f8]'
              : isHovered
                ? 'border-cyan-400/75 bg-[#162532] text-cyan-100'
                : 'border-[#283140] bg-[#12161d]/90 text-[#c5cdd8] hover:border-[#3e4c63] hover:bg-[#191f29]'
        }`}
      >
        <div className="flex min-w-0 flex-1 items-center gap-1">
          {hasChildren ? (
            <button
              type="button"
              aria-expanded={expanded}
              aria-label={`${expanded ? 'Replier' : 'Déplier'} ${comp.nom}`}
              onClick={() => setExpanded((v) => !v)}
              className="inline-flex min-h-[1.625rem] min-w-[1.625rem] shrink-0 items-center justify-center rounded-md text-[#c5cdd8] transition hover:bg-[#202734] hover:text-white"
            >
              {expanded ? (
                <ChevronDown className="h-3.5 w-3.5" aria-hidden="true" />
              ) : (
                <ChevronRight className="h-3.5 w-3.5" aria-hidden="true" />
              )}
            </button>
          ) : (
            <span
              aria-hidden="true"
              className="inline-flex min-h-[1.625rem] min-w-[1.625rem] shrink-0 items-center justify-center text-xs text-[#9aa5b5]"
            >
              •
            </span>
          )}

          <button
            type="button"
            aria-current={isSelected ? 'true' : undefined}
            onClick={() => onSelect(comp)}
            className="min-w-0 flex-1 rounded-md py-0.5 text-left"
          >
            <span className="flex flex-wrap items-center gap-1.5 text-xs font-semibold text-[#f3f5f8]">
              <span>{comp.nom}</span>
              <span className="rounded border border-[#3e4c63] bg-[#191f29] px-1 py-0 text-xs font-normal text-[#c5cdd8] tabular-nums">
                N{comp.niveauProfondeur}
              </span>
            </span>
            <span className="mt-0.5 block text-xs text-[#9aa5b5] tabular-nums">
              {comp.materiau} • {comp.poidsGrammes} g
            </span>
          </button>
        </div>

        <button
          type="button"
          aria-pressed={isIsolated}
          onClick={() => onIsolate(comp)}
          title="Isoler ce composant en 3D"
          className={`inline-flex min-h-[1.75rem] shrink-0 items-center gap-1 rounded-md border px-2 py-0.5 text-xs font-medium transition ${
            isIsolated
              ? 'border-amber-400/80 bg-amber-500/25 text-amber-200'
              : 'border-[#3e4c63] bg-[#191f29] text-[#f3f5f8] hover:border-cyan-400/70 hover:text-cyan-200'
          }`}
        >
          <Crosshair className="h-3 w-3" aria-hidden="true" />
          <span>{isIsolated ? 'Isolé' : 'Isoler'}</span>
        </button>
      </div>

      {hasChildren && expanded && visibleChildren.length > 0 && (
        <ul
          role="list"
          className="ml-3 mt-1.5 space-y-1.5 border-l border-[#334054] pl-2.5"
        >
          {visibleChildren.map((sc) => (
            <TreeNode
              key={sc.identifiant}
              comp={sc}
              selectedId={selectedId}
              hoveredId={hoveredId}
              isolatedId={isolatedId}
              forceExpandSignal={forceExpandSignal}
              searchTerm={searchTerm}
              compact={compact}
              onSelect={onSelect}
              onHover={onHover}
              onIsolate={onIsolate}
            />
          ))}
        </ul>
      )}
    </li>
  );
}

export default function ComponentTree({
  composants,
  totalCount,
  selectedId,
  hoveredId,
  isolatedId,
  onSelect,
  onHover,
  onIsolate,
  variant = 'docked',
  pinned = false,
  onTogglePin,
  onCloseOverlay,
}: ComponentTreeProps) {
  const headingId = useId();
  const filterId = useId();
  const [searchTerm, setSearchTerm] = useState('');
  const [allExpanded, setAllExpanded] = useState(true);
  const [expandTick, setExpandTick] = useState(0);

  const isOverlay = variant === 'overlay';

  const visibleRoots = useMemo(
    () =>
      searchTerm.trim()
        ? composants.filter((c) => matchesTreeFilter(c, searchTerm.trim()))
        : composants,
    [composants, searchTerm],
  );

  const handleToggleExpandAll = () => {
    const next = !allExpanded;
    setAllExpanded(next);
    setExpandTick((t) => (next ? Math.abs(t) + 1 : -(Math.abs(t) + 1)));
  };

  return (
    <section
      aria-labelledby={headingId}
      className={
        isOverlay
          ? 'flex max-h-full flex-col overflow-hidden'
          : 'border-t border-[#283140] pt-4'
      }
    >
      <div
        className={`flex items-center justify-between gap-2 ${
          isOverlay ? 'border-b border-[#283140] px-3 py-2.5' : 'mb-2.5'
        }`}
      >
        <h2
          id={headingId}
          className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wide text-[#f3f5f8]"
        >
          <Layers className="h-4 w-4 text-cyan-400" aria-hidden="true" />
          <span>Arborescence</span>
          {typeof totalCount === 'number' && (
            <span className="rounded border border-[#3e4c63] bg-[#191f29] px-1.5 py-0.5 font-mono text-xs font-normal text-cyan-300 tabular-nums">
              {totalCount}
            </span>
          )}
        </h2>

        <div className="flex items-center gap-1">
          <button
            type="button"
            onClick={handleToggleExpandAll}
            aria-label={allExpanded ? 'Replier toute l’arborescence' : 'Déplier toute l’arborescence'}
            title={allExpanded ? 'Tout replier' : 'Tout déplier'}
            className="inline-flex min-h-[1.75rem] min-w-[1.75rem] items-center justify-center rounded-md border border-[#3e4c63] bg-[#191f29] text-[#c5cdd8] transition hover:border-cyan-400/60 hover:text-white"
          >
            {allExpanded ? (
              <ChevronsDownUp className="h-3.5 w-3.5" aria-hidden="true" />
            ) : (
              <ChevronsUpDown className="h-3.5 w-3.5" aria-hidden="true" />
            )}
          </button>

          {isOverlay && onTogglePin && (
            <button
              type="button"
              aria-pressed={pinned}
              onClick={onTogglePin}
              aria-label={pinned ? 'Désépingler le cadre d’arborescence' : 'Épingler le cadre d’arborescence'}
              title={pinned ? 'Désépingler (fermeture auto hors survol)' : 'Épingler ouvert sur la scène 3D'}
              className={`inline-flex min-h-[1.75rem] min-w-[1.75rem] items-center justify-center rounded-md border transition ${
                pinned
                  ? 'border-cyan-400 bg-cyan-500/20 text-cyan-200'
                  : 'border-[#3e4c63] bg-[#191f29] text-[#c5cdd8] hover:border-cyan-400/60 hover:text-white'
              }`}
            >
              <Pin className="h-3.5 w-3.5" aria-hidden="true" />
            </button>
          )}

          {isOverlay && onCloseOverlay && (
            <button
              type="button"
              onClick={onCloseOverlay}
              aria-label="Masquer le cadre d’arborescence"
              title="Masquer"
              className="inline-flex min-h-[1.75rem] min-w-[1.75rem] items-center justify-center rounded-md border border-[#3e4c63] bg-[#191f29] text-[#c5cdd8] transition hover:text-white"
            >
              <X className="h-3.5 w-3.5" aria-hidden="true" />
            </button>
          )}
        </div>
      </div>

      {/* Filtre rapide de pièce dans l'arborescence */}
      <div className={isOverlay ? 'border-b border-[#283140] px-3 py-2' : 'mb-2.5'}>
        <div className="relative">
          <label htmlFor={filterId} className="sr-only">
            Filtrer une pièce dans l&apos;arborescence
          </label>
          <Search
            aria-hidden="true"
            className="pointer-events-none absolute left-2.5 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-[#9aa5b5]"
          />
          <input
            id={filterId}
            type="search"
            autoComplete="off"
            autoCorrect="off"
            spellCheck={false}
            value={searchTerm}
            onChange={(e) => setSearchTerm(e.target.value)}
            placeholder="Filtrer une pièce ou un matériau..."
            className="min-h-[2rem] w-full rounded-md border border-[#3e4c63] bg-[#0c0e12]/90 py-1 pl-8 pr-2.5 text-xs text-[#f3f5f8] placeholder-[#9aa5b5]"
          />
        </div>
      </div>

      <div
        className={
          isOverlay
            ? 'min-h-0 flex-1 overflow-y-auto overscroll-contain px-3 py-2.5'
            : ''
        }
      >
        {visibleRoots.length > 0 ? (
          <ul role="list" className="space-y-1.5">
            {visibleRoots.map((comp) => (
              <TreeNode
                key={comp.identifiant}
                comp={comp}
                selectedId={selectedId}
                hoveredId={hoveredId}
                isolatedId={isolatedId}
                forceExpandSignal={expandTick}
                searchTerm={searchTerm.trim()}
                compact={isOverlay}
                onSelect={onSelect}
                onHover={onHover}
                onIsolate={onIsolate}
              />
            ))}
          </ul>
        ) : (
          <p className="py-3 text-center text-xs text-[#c5cdd8]">
            Aucune pièce ne correspond à « {searchTerm} ».
          </p>
        )}
      </div>
    </section>
  );
}
