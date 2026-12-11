import { useState, type ChangeEvent, type FormEvent } from 'react';
import { Database, FileUp, PlusCircle, Trash2, Upload, X } from 'lucide-react';
import type { MenuItem, PageDetailArme } from '../types/armurerie';
import {
  deleteArmeAdmin,
  importCatalogueAdmin,
  uploadGlbModelAdmin,
  upsertArmeAdmin,
} from '../services/api';

interface AdminPanelProps {
  open: boolean;
  categories: MenuItem[];
  armes: PageDetailArme[];
  onClose: () => void;
  onRefresh: () => Promise<void>;
}

export default function AdminPanel({
  open,
  categories,
  armes,
  onClose,
  onRefresh,
}: AdminPanelProps) {
  const [tab, setTab] = useState<'import' | 'manage'>('import');
  const [importPreview, setImportPreview] = useState<string>('');
  const [importPayload, setImportPayload] = useState<unknown>(null);
  const [statusMsg, setStatusMsg] = useState<string | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  // Formulaire création rapide d'une fiche arme
  const [newId, setNewId] = useState('');
  const [newTitre, setNewTitre] = useState('');
  const [newCalibre, setNewCalibre] = useState('');
  const [newFabricant, setNewFabricant] = useState('');
  const [newPays, setNewPays] = useState('');
  const [newCatSlug, setNewCatSlug] = useState(categories[0]?.slug || 'pistolets');
  const [newModelUrl, setNewModelUrl] = useState('models/glock19.glb');
  const [newResume, setNewResume] = useState('');

  if (!open) return null;

  const handleImportFile = async (e: ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setErrorMsg(null);
    setStatusMsg(null);
    const text = await file.text();
    if (file.name.toLowerCase().endsWith('.xmi') || file.name.toLowerCase().endsWith('.xml')) {
      setImportPayload({ xmi: text });
      setImportPreview(`Modèle XMI détecté : ${file.name} (${(text.length / 1024).toFixed(1)} Ko)`);
    } else {
      try {
        const json = JSON.parse(text);
        setImportPayload(json);
        setImportPreview(
          `JSON IDM valide : ${json.armes?.length ?? 0} arme(s), ${json.categories?.length ?? 0} catégorie(s)`,
        );
      } catch {
        setErrorMsg('Fichier JSON invalide.');
      }
    }
  };

  const handleRunImport = async () => {
    if (!importPayload) return;
    setBusy(true);
    setErrorMsg(null);
    setStatusMsg(null);
    try {
      const res = await importCatalogueAdmin(importPayload);
      setStatusMsg(
        `${res.message} (${res.categoriesCount} catégories, ${res.armesCount} armes synchronisées).`,
      );
      await onRefresh();
    } catch (err) {
      setErrorMsg((err as Error).message);
    } finally {
      setBusy(false);
    }
  };

  const handleUploadGlb = async (e: ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setBusy(true);
    setErrorMsg(null);
    try {
      const uploaded = await uploadGlbModelAdmin(file);
      setNewModelUrl(uploaded.urlModele);
      setStatusMsg(`Modèle ${uploaded.urlModele} téléversé (${(uploaded.sizeBytes / 1024).toFixed(1)} Ko).`);
    } catch (err) {
      setErrorMsg((err as Error).message);
    } finally {
      setBusy(false);
    }
  };

  const handleCreateArme = async (e: FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setErrorMsg(null);
    setStatusMsg(null);
    const cat = categories.find((c) => c.slug === newCatSlug);
    const slug = newId.trim() || newTitre.trim().toLowerCase().replace(/[^a-z0-9]+/g, '-');
    const payload: PageDetailArme = {
      identifiant: slug,
      titre: newTitre.trim(),
      sousTitre: `${newCalibre.trim()}${newFabricant ? ` - ${newFabricant.trim()}` : ''}`,
      calibre: newCalibre.trim(),
      fabricant: newFabricant.trim(),
      nomCategorie: cat?.libelle || 'Pistolets',
      slugCategorie: newCatSlug,
      paysOrigine: newPays.trim() || 'Non précisé',
      resume: newResume.trim(),
      anneeIntroduction: 2024,
      longueurMm: 0,
      capaciteChargeur: 0,
      systemeFonctionnement: '',
      porteeEfficaceM: 0,
      cadenceTirCpm: 0,
      poidsTotalGrammes: 450,
      nbComposants: 2,
      scene3D: {
        urlModele: newModelUrl,
        formatWeb: newModelUrl.toLowerCase().endsWith('.gltf') ? 'GLTF' : 'GLB',
        echelle: 1.0,
        posX: 0,
        posY: 0,
        posZ: 0,
      },
      fichesComposants: [
        {
          identifiant: `${slug}-corps`,
          nom: 'Corps principal',
          nomNoeud3D: `${slug}_corps`,
          materiau: 'Acier & polymère',
          poidsGrammes: 300,
          poidsCumuleGrammes: 300,
          fonctionTechnique: 'Structure principale',
          description: 'Châssis principal de l\'arme.',
          niveauProfondeur: 1,
          aSousComposants: false,
          urlModeleSpecifique: '',
          eclatementX: 0,
          eclatementY: -0.25,
          eclatementZ: 0,
          sousPieces: [],
        },
        {
          identifiant: `${slug}-canon`,
          nom: 'Canon',
          nomNoeud3D: `${slug}_canon`,
          materiau: 'Acier forgé',
          poidsGrammes: 150,
          poidsCumuleGrammes: 150,
          fonctionTechnique: 'Guidage du projectile',
          description: 'Tube rayé de précision.',
          niveauProfondeur: 1,
          aSousComposants: false,
          urlModeleSpecifique: '',
          eclatementX: 0.4,
          eclatementY: 0.15,
          eclatementZ: 0,
          sousPieces: [],
        },
      ],
    };

    try {
      await upsertArmeAdmin(payload, true);
      setStatusMsg(`Arme '${payload.titre}' enregistrée.`);
      setNewId('');
      setNewTitre('');
      setNewCalibre('');
      setNewResume('');
      await onRefresh();
    } catch (err) {
      setErrorMsg((err as Error).message);
    } finally {
      setBusy(false);
    }
  };

  const handleDelete = async (id: string) => {
    setBusy(true);
    setErrorMsg(null);
    try {
      await deleteArmeAdmin(id);
      setStatusMsg(`Fiche '${id}' supprimée.`);
      await onRefresh();
    } catch (err) {
      setErrorMsg((err as Error).message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/85 p-4 backdrop-blur-sm">
      <div className="flex max-h-[90vh] w-full max-w-3xl flex-col overflow-hidden rounded-2xl border border-slate-700 bg-slate-900 shadow-2xl">
        <div className="flex items-center justify-between border-b border-slate-800 px-5 py-3.5">
          <div className="flex items-center gap-2 font-bold text-slate-100">
            <Database className="h-4 w-4 text-cyan-400" />
            Administration du catalogue IDM & Modèles 3D
          </div>
          <button
            type="button"
            onClick={onClose}
            className="rounded-lg p-1 text-slate-400 hover:bg-slate-800 hover:text-slate-100"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <div className="flex gap-2 border-b border-slate-800 bg-slate-950/60 px-5 py-2 text-xs">
          <button
            type="button"
            onClick={() => setTab('import')}
            className={`rounded-lg px-3 py-1.5 font-medium ${
              tab === 'import' ? 'bg-cyan-600 text-white' : 'text-slate-400 hover:text-slate-200'
            }`}
          >
            Import IDM (JSON / XMI Acceleo-ATL)
          </button>
          <button
            type="button"
            onClick={() => setTab('manage')}
            className={`rounded-lg px-3 py-1.5 font-medium ${
              tab === 'manage' ? 'bg-cyan-600 text-white' : 'text-slate-400 hover:text-slate-200'
            }`}
          >
            Gestion des fiches & .GLB ({armes.length})
          </button>
        </div>

        <div className="overflow-y-auto p-5 space-y-4">
          {statusMsg && (
            <div className="rounded-lg border border-emerald-500/40 bg-emerald-500/10 px-3 py-2 text-xs text-emerald-300">
              {statusMsg}
            </div>
          )}
          {errorMsg && (
            <div className="rounded-lg border border-rose-500/40 bg-rose-500/10 px-3 py-2 text-xs text-rose-300">
              {errorMsg}
            </div>
          )}

          {tab === 'import' ? (
            <div className="space-y-4">
              <div className="rounded-xl border border-dashed border-slate-700 bg-slate-950/60 p-6 text-center">
                <FileUp className="mx-auto mb-2 h-8 w-8 text-cyan-400" />
                <p className="text-sm font-medium text-slate-200">
                  Importer un catalogue généré depuis Eclipse (<code>catalogue.generated.json</code> ou{' '}
                  <code>catalogue_web.xmi</code>)
                </p>
                <p className="mt-1 text-xs text-slate-400">
                  Validation automatique selon le métamodèle <code>armurerieweb.ecore</code> avant mise à jour transactionnelle.
                </p>
                <label className="mt-4 inline-flex cursor-pointer items-center gap-2 rounded-lg bg-slate-800 px-4 py-2 text-xs font-semibold text-cyan-300 hover:bg-slate-700">
                  <Upload className="h-3.5 w-3.5" />
                  Choisir un fichier .json ou .xmi
                  <input type="file" accept=".json,.xmi,.xml" onChange={handleImportFile} className="hidden" />
                </label>
              </div>

              {importPreview && (
                <div className="flex items-center justify-between rounded-lg border border-cyan-500/40 bg-cyan-500/10 px-4 py-3 text-xs text-cyan-200">
                  <span>{importPreview}</span>
                  <button
                    type="button"
                    disabled={busy}
                    onClick={handleRunImport}
                    className="rounded-lg bg-cyan-600 px-3 py-1.5 font-semibold text-white hover:bg-cyan-500 disabled:opacity-50"
                  >
                    {busy ? 'Import...' : 'Exécuter l\'import'}
                  </button>
                </div>
              )}
            </div>
          ) : (
            <div className="space-y-5">
              <form onSubmit={handleCreateArme} className="grid grid-cols-1 gap-3 rounded-xl border border-slate-800 bg-slate-950/60 p-4 sm:grid-cols-2">
                <div className="sm:col-span-2 flex items-center gap-2 text-xs font-semibold text-slate-200">
                  <PlusCircle className="h-4 w-4 text-cyan-400" />
                  Ajouter une nouvelle fiche arme
                </div>
                <input
                  type="text"
                  required
                  placeholder="Nom (ex. SIG P226)"
                  value={newTitre}
                  onChange={(e) => setNewTitre(e.target.value)}
                  className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-1.5 text-xs text-slate-100"
                />
                <input
                  type="text"
                  placeholder="Identifiant slug (optionnel)"
                  value={newId}
                  onChange={(e) => setNewId(e.target.value)}
                  className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-1.5 text-xs text-slate-100"
                />
                <input
                  type="text"
                  required
                  placeholder="Calibre (ex. 9x19mm)"
                  value={newCalibre}
                  onChange={(e) => setNewCalibre(e.target.value)}
                  className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-1.5 text-xs text-slate-100"
                />
                <select
                  value={newCatSlug}
                  onChange={(e) => setNewCatSlug(e.target.value)}
                  className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-1.5 text-xs text-slate-100"
                >
                  {categories.map((c) => (
                    <option key={c.slug} value={c.slug}>
                      {c.libelle}
                    </option>
                  ))}
                </select>
                <input
                  type="text"
                  placeholder="Fabricant"
                  value={newFabricant}
                  onChange={(e) => setNewFabricant(e.target.value)}
                  className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-1.5 text-xs text-slate-100"
                />
                <input
                  type="text"
                  placeholder="Pays d'origine"
                  value={newPays}
                  onChange={(e) => setNewPays(e.target.value)}
                  className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-1.5 text-xs text-slate-100"
                />
                <div className="sm:col-span-2 flex flex-wrap items-center gap-2">
                  <input
                    type="text"
                    value={newModelUrl}
                    onChange={(e) => setNewModelUrl(e.target.value)}
                    placeholder="Chemin modèle .glb"
                    className="min-w-0 flex-1 rounded-lg border border-slate-700 bg-slate-900 px-3 py-1.5 text-xs text-slate-100"
                  />
                  <label className="cursor-pointer rounded-lg border border-slate-700 bg-slate-800 px-3 py-1.5 text-xs text-cyan-300 hover:border-cyan-500">
                    Téléverser .glb (≤ 5 Mo)
                    <input type="file" accept=".glb,.gltf" onChange={handleUploadGlb} className="hidden" />
                  </label>
                </div>
                <textarea
                  rows={2}
                  placeholder="Description encyclopédique..."
                  value={newResume}
                  onChange={(e) => setNewResume(e.target.value)}
                  className="sm:col-span-2 rounded-lg border border-slate-700 bg-slate-900 px-3 py-1.5 text-xs text-slate-100"
                />
                <div className="sm:col-span-2 flex justify-end">
                  <button
                    type="submit"
                    disabled={busy}
                    className="rounded-lg bg-cyan-600 px-4 py-1.5 text-xs font-semibold text-white hover:bg-cyan-500 disabled:opacity-50"
                  >
                    Enregistrer la fiche
                  </button>
                </div>
              </form>

              <div className="space-y-2">
                {armes.map((a) => (
                  <div
                    key={a.identifiant}
                    className="flex items-center justify-between rounded-lg border border-slate-800 bg-slate-950/70 px-3 py-2 text-xs"
                  >
                    <div>
                      <span className="font-semibold text-slate-100">{a.titre}</span>
                      <span className="ml-2 text-slate-400">
                        {a.nomCategorie} • {a.calibre}
                      </span>
                    </div>
                    <button
                      type="button"
                      onClick={() => handleDelete(a.identifiant)}
                      className="rounded p-1 text-slate-400 hover:bg-rose-500/20 hover:text-rose-300"
                      title="Supprimer cette fiche"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </button>
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
