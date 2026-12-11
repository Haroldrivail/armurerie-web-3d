import { useCallback, useEffect, useMemo, useState } from 'react';
import {
  Crosshair,
  Database,
  LogIn,
  LogOut,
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

  // Réinitialiser l'inspection 3D lorsqu'on change d'arme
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
    <div className="min-h-screen flex flex-col bg-slate-950 text-slate-100">
      {/* En-tête */}
      <header className="border-b border-slate-800 bg-slate-900/90 px-4 py-3 sm:px-6">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-3">
            <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-cyan-500/15 text-cyan-400 ring-1 ring-cyan-500/30">
              <Crosshair className="h-5 w-5" />
            </div>
            <div>
              <div className="flex items-center gap-2">
                <h1 className="text-base font-bold tracking-tight text-white sm:text-lg">
                  {catalogue.titreSite}
                </h1>
                <span
                  className={`inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-[10px] font-medium ${
                    dataSource === 'api'
                      ? 'bg-emerald-500/15 text-emerald-300 ring-1 ring-emerald-500/30'
                      : 'bg-slate-800 text-slate-300 ring-1 ring-slate-700'
                  }`}
                >
                  <Database className="h-3 w-3" />
                  {dataSource === 'api' ? 'API PostgreSQL' : 'Catalogue IDM local'}
                </span>
              </div>
              <p className="text-xs text-slate-400">
                Chaîne IDM Eclipse (Ecore / OCL / Xtext / ATL / Acceleo) • {catalogue.nbTotalArmes}{' '}
                armes interactives
              </p>
            </div>
          </div>

          <div className="flex items-center gap-2">
            {user?.role === 'ADMIN' && (
              <button
                type="button"
                onClick={() => setAdminOpen(true)}
                className="inline-flex items-center gap-1.5 rounded-lg border border-cyan-500/40 bg-cyan-500/15 px-3 py-1.5 text-xs font-semibold text-cyan-300 hover:bg-cyan-500/25"
              >
                <SlidersHorizontal className="h-3.5 w-3.5" />
                Administration
              </button>
            )}

            {user ? (
              <div className="flex items-center gap-2 rounded-lg border border-slate-700 bg-slate-800/80 px-3 py-1.5 text-xs">
                <span className="font-medium text-slate-200">{user.nom}</span>
                <span className="rounded bg-slate-700 px-1.5 py-0.5 text-[10px] text-cyan-300">
                  {user.role}
                </span>
                <button
                  type="button"
                  onClick={handleLogout}
                  title="Se déconnecter"
                  className="ml-1 text-slate-400 hover:text-rose-300"
                >
                  <LogOut className="h-3.5 w-3.5" />
                </button>
              </div>
            ) : (
              <button
                type="button"
                onClick={() => setAuthOpen(true)}
                className="inline-flex items-center gap-1.5 rounded-lg border border-slate-700 bg-slate-800 px-3 py-1.5 text-xs font-medium text-slate-200 hover:border-cyan-500/50 hover:text-cyan-300"
              >
                <LogIn className="h-3.5 w-3.5" />
                Connexion
              </button>
            )}
          </div>
        </div>
      </header>

      {/* Barre de catégories & filtres multi-critères */}
      <FilterBar
        categories={catalogue.categories}
        totalArmes={catalogue.nbTotalArmes}
        filters={filters}
        facets={facets}
        canFilterFavorites={Boolean(user)}
        onChange={setFilters}
        onReset={() => setFilters(DEFAULT_FILTERS)}
      />

      {/* Espace de travail principal */}
      <main className="mx-auto grid w-full max-w-[1600px] flex-1 grid-cols-1 gap-4 p-4 sm:p-5 lg:grid-cols-12">
        {/* Colonne gauche : Catalogue filtré */}
        <div className="lg:col-span-3 xl:col-span-2">
          <CatalogSidebar
            armes={filteredArmes}
            selectedArmeId={activeArme?.identifiant ?? null}
            favoriteIds={favoriteIds}
            onSelectArme={handleSelectArme}
          />
        </div>

        {/* Colonne centrale : Visionneuse 3D + Arborescence */}
        <div className="space-y-4 lg:col-span-5 xl:col-span-6">
          {activeArme ? (
            <>
              <Viewer3D
                arme={activeArme}
                selectedId={selectedCompId}
                hoveredId={hoveredCompId}
                inspectionStack={inspectionStack}
                onSelectComponent={handleSelectComponent}
                onHoverComponent={setHoveredCompId}
                onIsolateComponent={handleIsolateComponent}
                onBreadcrumbNavigate={handleBreadcrumbNavigate}
              />

              <ComponentTree
                composants={activeArme.fichesComposants}
                selectedId={selectedCompId}
                hoveredId={hoveredCompId}
                isolatedId={isolatedId}
                onSelect={handleSelectComponent}
                onHover={setHoveredCompId}
                onIsolate={handleIsolateComponent}
              />
            </>
          ) : (
            <div className="rounded-xl border border-slate-800 bg-slate-900 p-10 text-center text-sm text-slate-400">
              Sélectionnez une arme ou ajustez vos filtres pour afficher la scène 3D.
            </div>
          )}
        </div>

        {/* Colonne droite : Fiche technique dynamique */}
        <div className="lg:col-span-4 xl:col-span-4">
          {activeArme && (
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
          )}
        </div>
      </main>

      {/* Pied de page légal académique (section 2.4) */}
      <footer className="border-t border-slate-800 bg-slate-900/70 px-4 py-2.5 text-center text-[11px] text-slate-400">
        <span className="inline-flex items-center gap-1.5">
          <Shield className="h-3.5 w-3.5 text-cyan-500" />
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
