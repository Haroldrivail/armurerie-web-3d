import { useEffect, useState } from 'react';
import { ChevronDown, ChevronRight, Crosshair, Layers } from 'lucide-react';
import type { ComposantVue } from '../types/armurerie';

interface ComponentTreeProps {
  composants: ComposantVue[];
  selectedId: string | null;
  hoveredId: string | null;
  isolatedId: string | null;
  onSelect: (comp: ComposantVue) => void;
  onHover: (id: string | null) => void;
  onIsolate: (comp: ComposantVue) => void;
}

interface TreeNodeProps {
  comp: ComposantVue;
  selectedId: string | null;
  hoveredId: string | null;
  isolatedId: string | null;
  onSelect: (comp: ComposantVue) => void;
  onHover: (id: string | null) => void;
  onIsolate: (comp: ComposantVue) => void;
}

function TreeNode({
  comp,
  selectedId,
  hoveredId,
  isolatedId,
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
    if (isIsolated || isSelected) {
      setExpanded(true);
    }
  }, [isIsolated, isSelected]);

  return (
    <li className="select-none">
      <div
        onMouseEnter={() => onHover(comp.identifiant)}
        onMouseLeave={() => onHover(null)}
        onClick={() => onSelect(comp)}
        className={`group flex cursor-pointer items-center justify-between gap-2 rounded-lg border px-2.5 py-2 transition ${
          isIsolated
            ? 'border-amber-500/70 bg-amber-500/15 text-amber-100'
            : isSelected
              ? 'border-amber-400/60 bg-slate-800/90 text-slate-100'
              : isHovered
                ? 'border-cyan-500/60 bg-cyan-500/10 text-cyan-100'
                : 'border-slate-800/80 bg-slate-900/60 text-slate-300 hover:border-slate-700 hover:bg-slate-800/60'
        }`}
      >
        <div className="flex min-w-0 items-center gap-1.5">
          {hasChildren ? (
            <button
              type="button"
              onClick={(e) => {
                e.stopPropagation();
                setExpanded((v) => !v);
              }}
              className="rounded p-0.5 text-slate-400 hover:bg-slate-700 hover:text-slate-100"
              aria-label={expanded ? 'Replier' : 'Déplier'}
            >
              {expanded ? <ChevronDown className="h-3.5 w-3.5" /> : <ChevronRight className="h-3.5 w-3.5" />}
            </button>
          ) : (
            <span className="inline-block w-4 text-center text-[10px] text-slate-600">•</span>
          )}

          <div className="min-w-0">
            <div className="flex items-center gap-1.5 truncate text-xs font-semibold">
              <span className="truncate">{comp.nom}</span>
              <span className="rounded bg-slate-800 px-1.5 py-0.5 text-[10px] font-normal text-slate-400">
                Niv.{comp.niveauProfondeur}
              </span>
            </div>
            <div className="truncate text-[11px] text-slate-400">
              {comp.materiau} • {comp.poidsGrammes} g
              {hasChildren && ` • ${comp.sousPieces.length} sous-pièce(s)`}
            </div>
          </div>
        </div>

        <button
          type="button"
          onClick={(e) => {
            e.stopPropagation();
            onIsolate(comp);
          }}
          title="Isoler ce composant en 3D"
          className={`shrink-0 rounded-md border px-2 py-1 text-[11px] font-medium transition ${
            isIsolated
              ? 'border-amber-400/60 bg-amber-500/20 text-amber-200'
              : 'border-slate-700 bg-slate-800/80 text-slate-300 hover:border-cyan-500/60 hover:text-cyan-300'
          }`}
        >
          <span className="inline-flex items-center gap-1">
            <Crosshair className="h-3 w-3" />
            {isIsolated ? 'Isolé' : 'Isoler'}
          </span>
        </button>
      </div>

      {hasChildren && expanded && (
        <ul className="mt-1.5 space-y-1.5 border-l border-slate-800 pl-3 ml-2.5">
          {comp.sousPieces.map((sc) => (
            <TreeNode
              key={sc.identifiant}
              comp={sc}
              selectedId={selectedId}
              hoveredId={hoveredId}
              isolatedId={isolatedId}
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
  selectedId,
  hoveredId,
  isolatedId,
  onSelect,
  onHover,
  onIsolate,
}: ComponentTreeProps) {
  return (
    <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-4">
      <div className="mb-3 flex items-center justify-between">
        <h3 className="flex items-center gap-2 text-sm font-semibold text-slate-100">
          <Layers className="h-4 w-4 text-cyan-400" />
          Arborescence hiérarchique des composants
        </h3>
        <span className="text-xs text-slate-400">Survol / Clic synchronisés</span>
      </div>

      <ul className="space-y-1.5">
        {composants.map((comp) => (
          <TreeNode
            key={comp.identifiant}
            comp={comp}
            selectedId={selectedId}
            hoveredId={hoveredId}
            isolatedId={isolatedId}
            onSelect={onSelect}
            onHover={onHover}
            onIsolate={onIsolate}
          />
        ))}
      </ul>
    </div>
  );
}
