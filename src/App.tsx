import { useCallback, useEffect, useMemo, useState } from 'react';
import {
  Crosshair,
  Database,
  LogIn,
  LogOut,
  PanelLeft,
  PanelRight,
  Shield,
  SlidersHorizontal,
} from 'lucide-react';
import type {
  CatalogueData,
  ComposantVue,
  FilterState,
  UserProfile,
} from './types/armurerie';
import { catalogueData as fallbackCatalogue } from './generated/catalogue.generated';
import { generatedSiteConfig } from './generated/siteConfig.generated';
import {
  fetchCurrentUser,
  fetchFavorites,
  loadCatalogue,
  setStoredToken,
  toggleFavoriteApi,
} from './services/api';
import {
  extractFacets,
  filterArmes,
  findComponentById,
  findPathToComponent,
} from './utils/componentTree';
import FilterBar from './components/FilterBar';
import CatalogSidebar from './components/CatalogSidebar';
import Viewer3D from './components/Viewer3D';
import ComponentTree from './components/ComponentTree';
import TechnicalSheet from './components/TechnicalSheet';
import AuthModal from './components/AuthModal';
import AdminPanel from './components/AdminPanel';

const DEFAULT_FILTERS: FilterState = {
  categorie: 'all',
  calibre: 'all',
  fabricant: 'all',
  pays: 'all',
  search: '',
  onlyFavorites: false,
};

export default function App() {
  const [catalogue, setCatalogue] = useState<CatalogueData>(fallbackCatalogue);
  const [dataSource, setDataSource] = useState<'api' | 'local'>('local');
  const [filters, setFilters] = useState<FilterState>(DEFAULT_FILTERS);
  const [selectedArmeId, setSelectedArmeId] = useState<string | null>(
    fallbackCatalogue.armes[0]?.identifiant ?? null,
  );
  const [selectedCompId, setSelectedCompId] = useState<string | null>(null);
  const [hoveredCompId, setHoveredCompId] = useState<string | null>(null);
  const [inspectionStack, setInspectionStack] = useState<ComposantVue[]>([]);

  // Panneaux latéraux escamotables pour maximiser l'atelier d'inspection 3D
  const [leftCatalogOpen, setLeftCatalogOpen] = useState(true);
  const [rightInspectorOpen, setRightInspectorOpen] = useState(true);

  const [user, setUser] = useState<UserProfile | null>(null);
  const [favoriteIds, setFavoriteIds] = useState<string[]>([]);
  const [authOpen, setAuthOpen] = useState(false);
  const [adminOpen, setAdminOpen] = useState(false);

  const refreshAll = useCallback(async () => {
    const res = await loadCatalogue();
    setCatalogue(res.data);
    setDataSource(res.source);
  }, []);

  useEffect(() => {
    refreshAll();
    fetchCurrentUser().then(async (u) => {
      if (u) {
        setUser(u);
        setFavoriteIds(await fetchFavorites());
      }
    });
  }, [refreshAll]);

  const facets = useMemo(() => extractFacets(catalogue.armes), [catalogue.armes]);

  const filteredArmes = useMemo(
    () => filterArmes(catalogue.armes, filters, favoriteIds),
    [catalogue.armes, filters, favoriteIds],
  );

  const activeArme = useMemo(
    () =>
      filteredArmes.find((a) => a.identifiant === selectedArmeId) ||
      filteredArmes[0] ||
      null,
    [filteredArmes, selectedArmeId],
  );

  useEffect(() => {
    if (activeArme) {
      document.title = `${activeArme.titre} | ${catalogue.titreSite}`;
    } else {
      document.title = catalogue.titreSite;
    }
  }, [activeArme, catalogue.titreSite]);

  const handleSelectArme = (armeId: string) => {
    setSelectedArmeId(armeId);
    setSelectedCompId(null);
    setHoveredCompId(null);
    setInspectionStack([]);
  };

  const selectedComponent = useMemo(
    () =>
      activeArme ? findComponentById(activeArme.fichesComposants, selectedCompId) : null,
    [activeArme, selectedCompId],
  );

  const handleSelectComponent = useCallback((comp: ComposantVue | null) => {
    setSelectedCompId(comp ? comp.identifiant : null);
  }, []);

  const handleIsolateComponent = useCallback(
    (comp: ComposantVue) => {
      if (!activeArme) return;
      const fullPath = findPathToComponent(activeArme.fichesComposants, comp.identifiant);
      if (fullPath.length > 0) {
        setInspectionStack(fullPath);
        setSelectedCompId(comp.identifiant);
      }
    },
    [activeArme],
  );

  const handleBreadcrumbNavigate = useCallback(
    (depthIndex: number) => {
      if (depthIndex < 0) {
        setInspectionStack([]);
        setSelectedCompId(null);
        return;
      }
      const nextStack = inspectionStack.slice(0, depthIndex + 1);
      setInspectionStack(nextStack);
      setSelectedCompId(nextStack[nextStack.length - 1]?.identifiant ?? null);
    },
    [inspectionStack],
  );

  const handleToggleFavorite = async () => {
    if (!activeArme || !user) return;
    const isFav = favoriteIds.includes(activeArme.identifiant);
    try {
      await toggleFavoriteApi(activeArme.identifiant, isFav);
      setFavoriteIds((prev) =>
        isFav ? prev.filter((id) => id !== activeArme.identifiant) : [...prev, activeArme.identifiant],
      );
    } catch {
      // Ignorer si API hors ligne
    }
  };

  const handleLogout = () => {
    setStoredToken(null);
    setUser(null);
    setFavoriteIds([]);
    setAdminOpen(false);
  };

  const isolatedId =
    inspectionStack.length > 0 ? inspectionStack[inspectionStack.length - 1].identifiant : null;

  return (
    <div className="flex min-h-screen flex-col bg-[#0c0e12] text-[#f3f5f8] lg:h-[100dvh] lg:overflow-hidden">
      <a href="#main-workspace" className="skip-link">
        Aller à l&apos;espace d&apos;inspection 3D
      </a>

      {/* Barre supérieure compacte sur une seule ligne (< 6% de la hauteur d'écran) */}
      <header className="shrink-0 border-b border-[#283140] bg-[#12161d] px-3 py-2 sm:px-5">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2.5">
            <button
              type="button"
              aria-pressed={leftCatalogOpen}
              onClick={() => setLeftCatalogOpen((v) => !v)}
              aria-label={leftCatalogOpen ? 'Masquer le panneau catalogue' : 'Afficher le panneau catalogue'}
              title={leftCatalogOpen ? 'Masquer le catalogue' : 'Afficher le catalogue'}
              className={`hidden min-h-[2rem] min-w-[2rem] items-center justify-center rounded-lg border transition lg:inline-flex ${
                leftCatalogOpen
                  ? 'border-cyan-400/50 bg-cyan-500/15 text-cyan-200'
                  : 'border-[#3e4c63] bg-[#191f29] text-[#c5cdd8] hover:text-white'
              }`}
            >
              <PanelLeft className="h-4 w-4" aria-hidden="true" />
            </button>

            <div
              aria-hidden="true"
              className="flex min-h-[2rem] min-w-[2rem] items-center justify-center rounded-lg border border-cyan-500/35 bg-cyan-500/10 text-cyan-300"
            >
              <Crosshair className="h-4 w-4" aria-hidden="true" />
            </div>

            <div className="flex flex-wrap items-center gap-2">
              <h1 className="text-sm font-bold text-white sm:text-base">
                {catalogue.titreSite}
              </h1>
              <span
                className={`inline-flex items-center gap-1 rounded-md border px-2 py-0.5 text-xs font-medium ${
                  dataSource === 'api'
                    ? 'border-emerald-500/40 bg-emerald-500/15 text-emerald-200'
                    : 'border-[#3e4c63] bg-[#191f29] text-[#c5cdd8]'
                }`}
              >
                <Database className="h-3 w-3" aria-hidden="true" />
                {dataSource === 'api' ? 'PostgreSQL' : 'Local'}
              </span>
            </div>
          </div>

          <div className="flex items-center gap-1.5">
            {user?.role === 'ADMIN' && (
              <button
                type="button"
                onClick={() => setAdminOpen(true)}
                className="inline-flex min-h-[2rem] items-center gap-1.5 rounded-lg border border-cyan-500/45 bg-cyan-500/15 px-2.5 py-1 text-xs font-semibold text-cyan-200 transition hover:bg-cyan-500/25"
              >
                <SlidersHorizontal className="h-3.5 w-3.5" aria-hidden="true" />
                <span>Administration</span>
              </button>
            )}

            {user ? (
              <div className="flex min-h-[2rem] items-center gap-1.5 rounded-lg border border-[#3e4c63] bg-[#191f29] px-2.5 py-0.5 text-xs">
                <span className="font-medium text-[#f3f5f8]">{user.nom}</span>
                <span className="rounded border border-cyan-500/35 bg-cyan-500/15 px-1.5 py-0 text-xs font-semibold text-cyan-200">
                  {user.role}
                </span>
                <button
                  type="button"
                  onClick={handleLogout}
                  aria-label="Se déconnecter"
                  title="Se déconnecter"
                  className="inline-flex min-h-[1.625rem] min-w-[1.625rem] items-center justify-center rounded-md text-[#c5cdd8] transition hover:bg-rose-500/15 hover:text-rose-300"
                >
                  <LogOut className="h-3.5 w-3.5" aria-hidden="true" />
                </button>
              </div>
            ) : (
              <button
                type="button"
                onClick={() => setAuthOpen(true)}
                className="inline-flex min-h-[2rem] items-center gap-1.5 rounded-lg border border-[#3e4c63] bg-[#191f29] px-2.5 py-1 text-xs font-medium text-[#f3f5f8] transition hover:border-cyan-400/60 hover:text-cyan-200"
              >
                <LogIn className="h-3.5 w-3.5" aria-hidden="true" />
                <span>Connexion</span>
              </button>
            )}

            <button
              type="button"
              aria-pressed={rightInspectorOpen}
              onClick={() => setRightInspectorOpen((v) => !v)}
              aria-label={rightInspectorOpen ? 'Masquer l’inspecteur technique' : 'Afficher l’inspecteur technique'}
              title={rightInspectorOpen ? 'Masquer la fiche technique' : 'Afficher la fiche technique'}
              className={`hidden min-h-[2rem] min-w-[2rem] items-center justify-center rounded-lg border transition lg:inline-flex ${
                rightInspectorOpen
                  ? 'border-cyan-400/50 bg-cyan-500/15 text-cyan-200'
                  : 'border-[#3e4c63] bg-[#191f29] text-[#c5cdd8] hover:text-white'
              }`}
            >
              <PanelRight className="h-4 w-4" aria-hidden="true" />
            </button>
          </div>
        </div>
      </header>

      {/* Barre de catégories & recherche sur une ligne */}
      <FilterBar
        categories={catalogue.categories}
        totalArmes={catalogue.nbTotalArmes}
        filters={filters}
        facets={facets}
        filteredCount={filteredArmes.length}
        canFilterFavorites={Boolean(user)}
        onChange={setFilters}
        onReset={() => setFilters(DEFAULT_FILTERS)}
      />

      {/* Atelier d'inspection 3D pleine hauteur sans scroll de page sur Desktop */}
      <main
        id="main-workspace"
        tabIndex={-1}
        className="flex min-h-0 flex-1 flex-col lg:flex-row"
      >
        {/* Rail gauche escamotable : Catalogue */}
        {leftCatalogOpen && (
          <div className="max-h-72 shrink-0 border-b border-[#283140] lg:h-full lg:max-h-none lg:w-[17.5rem] lg:border-b-0 lg:border-r xl:w-[19rem]">
            <CatalogSidebar
              armes={filteredArmes}
              selectedArmeId={activeArme?.identifiant ?? null}
              favoriteIds={favoriteIds}
              onSelectArme={handleSelectArme}
            />
          </div>
        )}

        {/* Scène centrale 3D pleine surface (inclut l'arborescence flottante en survol, y compris en plein écran) */}
        <div className="relative flex min-h-[26rem] min-w-0 flex-1 flex-col lg:min-h-0">
          {activeArme ? (
            <Viewer3D
              arme={activeArme}
              selectedId={selectedCompId}
              selectedComponent={selectedComponent}
              hoveredId={hoveredCompId}
              inspectionStack={inspectionStack}
              showFloatingSpecCard={!rightInspectorOpen}
              onSelectComponent={handleSelectComponent}
              onHoverComponent={setHoveredCompId}
              onIsolateComponent={handleIsolateComponent}
              onBreadcrumbNavigate={handleBreadcrumbNavigate}
            />
          ) : (
            <div className="flex flex-1 items-center justify-center bg-[#080a0e] p-8 text-center text-sm text-[#c5cdd8]">
              Aucune arme affichée. Ajustez ou réinitialisez les critères de filtrage.
            </div>
          )}
        </div>

        {/* Inspecteur droit escamotable à défilement indépendant : Fiche technique + Nomenclature */}
        {rightInspectorOpen && activeArme && (
          <aside
            aria-label="Inspecteur technique et nomenclature"
            className="shrink-0 border-t border-[#283140] bg-[#12161d] p-4 lg:h-full lg:w-[22.5rem] lg:overflow-y-auto lg:overscroll-contain lg:border-l lg:border-t-0 xl:w-[24.5rem]"
          >
            <TechnicalSheet
              arme={activeArme}
              selectedComponent={selectedComponent}
              inspectionStack={inspectionStack}
              isFavorite={favoriteIds.includes(activeArme.identifiant)}
              canFavorite={Boolean(user)}
              onToggleFavorite={handleToggleFavorite}
              onSelectComponent={handleSelectComponent}
              onHoverComponent={setHoveredCompId}
              onIsolateComponent={handleIsolateComponent}
              onReturnToWeapon={() => handleBreadcrumbNavigate(-1)}
            />

            <div className="mt-5">
              <ComponentTree
                variant="docked"
                composants={activeArme.fichesComposants}
                totalCount={activeArme.nbComposants}
                selectedId={selectedCompId}
                hoveredId={hoveredCompId}
                isolatedId={isolatedId}
                onSelect={handleSelectComponent}
                onHover={setHoveredCompId}
                onIsolate={handleIsolateComponent}
              />
            </div>
          </aside>
        )}
      </main>

      {/* Pied de page légal académique ultra-fin */}
      <footer className="shrink-0 border-t border-[#283140] bg-[#12161d] px-4 py-1.5 text-center text-xs text-[#9aa5b5]">
        <span className="inline-flex items-center gap-1.5">
          <Shield className="h-3 w-3 text-cyan-400" aria-hidden="true" />
          {generatedSiteConfig.academicBanner}
        </span>
      </footer>

      <AuthModal
        open={authOpen}
        onClose={() => setAuthOpen(false)}
        onSuccess={async (u) => {
          setUser(u);
          setFavoriteIds(await fetchFavorites());
        }}
      />

      <AdminPanel
        open={adminOpen}
        categories={catalogue.categories}
        armes={catalogue.armes}
        onClose={() => setAdminOpen(false)}
        onRefresh={refreshAll}
      />
    </div>
  );
}
