import { useEffect, useId, useRef, useState, type ChangeEvent, type FormEvent } from 'react';
import {
  AlertCircle,
  CheckCircle2,
  Database,
  FileUp,
  PlusCircle,
  Trash2,
  Upload,
  X,
} from 'lucide-react';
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
  const dialogRef = useRef<HTMLDialogElement | null>(null);
  const titleId = useId();
  const baseId = useId();

  const [tab, setTab] = useState<'import' | 'manage'>('import');
  const [importPreview, setImportPreview] = useState<string>('');
  const [importPayload, setImportPayload] = useState<unknown>(null);
  const [statusMsg, setStatusMsg] = useState<string | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const [newId, setNewId] = useState('');
  const [newTitre, setNewTitre] = useState('');
  const [newCalibre, setNewCalibre] = useState('');
  const [newFabricant, setNewFabricant] = useState('');
  const [newPays, setNewPays] = useState('');
  const [newCatSlug, setNewCatSlug] = useState(categories[0]?.slug || 'pistolets');
  const [newModelUrl, setNewModelUrl] = useState('models/glock19.glb');
  const [newResume, setNewResume] = useState('');

  useEffect(() => {
    const dialog = dialogRef.current;
    if (!dialog) return;
    if (open) {
      if (!dialog.open) {
        if (typeof dialog.showModal === 'function') {
          dialog.showModal();
        } else {
          dialog.setAttribute('open', '');
        }
      }
    } else if (dialog.open) {
      if (typeof dialog.close === 'function') {
        dialog.close();
      } else {
        dialog.removeAttribute('open');
      }
    }
  }, [open]);

  useEffect(() => {
    const dialog = dialogRef.current;
    if (!dialog || 'closedBy' in HTMLDialogElement.prototype) return;
    let pressedOutside = false;
    const isOutside = (e: PointerEvent) => {
      const r = dialog.getBoundingClientRect();
      return e.clientX < r.left || e.clientX > r.right || e.clientY < r.top || e.clientY > r.bottom;
    };
    const onDown = (e: PointerEvent) => {
      pressedOutside = e.target === dialog && isOutside(e);
    };
    const onUp = (e: PointerEvent) => {
      if (pressedOutside && e.target === dialog && isOutside(e)) {
        dialog.close();
      }
      pressedOutside = false;
    };
    dialog.addEventListener('pointerdown', onDown);
    dialog.addEventListener('pointerup', onUp);
    return () => {
      dialog.removeEventListener('pointerdown', onDown);
      dialog.removeEventListener('pointerup', onUp);
    };
  }, []);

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
      setStatusMsg(
        `Modèle ${uploaded.urlModele} téléversé (${(uploaded.sizeBytes / 1024).toFixed(1)} Ko).`,
      );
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
          description: "Châssis principal de l'arme.",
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

  const handleDelete = async (id: string, titre: string) => {
    setBusy(true);
    setErrorMsg(null);
    try {
      await deleteArmeAdmin(id);
      setStatusMsg(`Fiche '${titre}' supprimée.`);
      await onRefresh();
    } catch (err) {
      setErrorMsg((err as Error).message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <dialog
      ref={dialogRef}
      aria-labelledby={titleId}
      onClose={onClose}
      className="w-full max-w-3xl rounded-lg border border-[#3e4c63] bg-[#12161d] p-0 text-[#f3f5f8] shadow-2xl"
      {...({ closedby: 'any' } as Record<string, string>)}
    >
      <div className="flex max-h-[88vh] flex-col">
        <div className="flex items-center justify-between border-b border-[#283140] px-5 py-3.5">
          <h1 id={titleId} className="flex items-center gap-2 text-base font-bold text-[#f3f5f8]">
            <Database className="h-4 w-4 text-cyan-400" aria-hidden="true" />
            Administration du catalogue & Modèles 3D
          </h1>
          <button
            type="button"
            onClick={onClose}
            aria-label="Fermer le panneau d'administration"
            className="inline-flex min-h-[2rem] min-w-[2rem] items-center justify-center rounded-md text-[#c5cdd8] transition hover:bg-[#202734] hover:text-white"
          >
            <X className="h-4 w-4" aria-hidden="true" />
          </button>
        </div>

        <div
          role="tablist"
          aria-label="Sections d'administration"
          className="flex gap-2 border-b border-[#283140] bg-[#0c0e12] px-5 py-2 text-xs"
        >
          <button
            type="button"
            role="tab"
            aria-selected={tab === 'import'}
            onClick={() => setTab('import')}
            className={`min-h-[2.25rem] rounded-md px-3 py-1.5 font-semibold transition ${
              tab === 'import' ? 'bg-cyan-600 text-white' : 'text-[#c5cdd8] hover:text-white'
            }`}
          >
            Import JSON / XMI
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={tab === 'manage'}
            onClick={() => setTab('manage')}
            className={`min-h-[2.25rem] rounded-md px-3 py-1.5 font-semibold tabular-nums transition ${
              tab === 'manage' ? 'bg-cyan-600 text-white' : 'text-[#c5cdd8] hover:text-white'
            }`}
          >
            Fiches & .GLB ({armes.length})
          </button>
        </div>

        <div className="space-y-5 overflow-y-auto p-5">
          {statusMsg && (
            <div
              role="status"
              aria-live="polite"
              className="flex items-start gap-2 rounded-lg border border-emerald-400/45 bg-emerald-500/15 px-3 py-2 text-xs text-emerald-200"
            >
              <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-emerald-300" aria-hidden="true" />
              <span>{statusMsg}</span>
            </div>
          )}
          {errorMsg && (
            <div
              role="alert"
              className="flex items-start gap-2 rounded-lg border border-rose-400/50 bg-rose-500/15 px-3 py-2 text-xs text-rose-200"
            >
              <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-rose-300" aria-hidden="true" />
              <span>{errorMsg}</span>
            </div>
          )}

          {tab === 'import' ? (
            <div className="space-y-4">
              <div className="rounded-lg border border-dashed border-[#3e4c63] bg-[#0c0e12] p-6 text-center">
                <FileUp className="mx-auto mb-2 h-8 w-8 text-cyan-400" aria-hidden="true" />
                <p className="text-sm font-semibold text-[#f3f5f8]">
                  Synchroniser un modèle généré (<code>catalogue.generated.json</code> ou{' '}
                  <code>catalogue_web.xmi</code>)
                </p>
                <p className="mt-1 text-xs text-[#c5cdd8]">
                  Validation conforme à <code>armurerieweb.ecore</code> avant mise à jour transactionnelle.
                </p>
                <label
                  htmlFor={`${baseId}-import-file`}
                  className="mt-4 inline-flex min-h-[2.5rem] cursor-pointer items-center gap-2 rounded-lg border border-[#3e4c63] bg-[#191f29] px-4 py-2 text-xs font-semibold text-cyan-200 transition hover:border-cyan-400"
                >
                  <Upload className="h-3.5 w-3.5" aria-hidden="true" />
                  Sélectionner un fichier .json ou .xmi
                </label>
                <input
                  id={`${baseId}-import-file`}
                  type="file"
                  accept=".json,.xmi,.xml"
                  onChange={handleImportFile}
                  className="sr-only"
                />
              </div>

              {importPreview && (
                <div className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-cyan-400/45 bg-cyan-500/10 px-4 py-3 text-xs text-cyan-100">
                  <span>{importPreview}</span>
                  <button
                    type="button"
                    disabled={busy}
                    onClick={handleRunImport}
                    className="min-h-[2.25rem] rounded-lg bg-cyan-600 px-3.5 py-1.5 font-semibold text-white transition hover:bg-cyan-500 disabled:opacity-50"
                  >
                    {busy ? 'Import en cours...' : "Exécuter l'import"}
                  </button>
                </div>
              )}
            </div>
          ) : (
            <div className="space-y-6">
              <form
                onSubmit={handleCreateArme}
                className="grid grid-cols-1 gap-3.5 border-b border-[#283140] pb-5 sm:grid-cols-2"
              >
                <h2 className="sm:col-span-2 flex items-center gap-2 text-sm font-semibold text-[#f3f5f8]">
                  <PlusCircle className="h-4 w-4 text-cyan-400" aria-hidden="true" />
                  Nouvelle fiche arme
                </h2>

                <div>
                  <label htmlFor={`${baseId}-titre`} className="block text-xs font-medium text-[#c5cdd8]">
                    Désignation *
                  </label>
                  <input
                    id={`${baseId}-titre`}
                    name="titre"
                    type="text"
                    required
                    placeholder="ex. SIG P226"
                    value={newTitre}
                    onChange={(e) => setNewTitre(e.target.value)}
                    className="mt-1 min-h-[2.25rem] w-full rounded-lg border border-[#3e4c63] bg-[#0c0e12] px-3 py-1.5 text-xs text-[#f3f5f8]"
                  />
                </div>

                <div>
                  <label htmlFor={`${baseId}-slug`} className="block text-xs font-medium text-[#c5cdd8]">
                    Identifiant slug (optionnel)
                  </label>
                  <input
                    id={`${baseId}-slug`}
                    name="identifiant"
                    type="text"
                    autoCorrect="off"
                    autoCapitalize="none"
                    spellCheck={false}
                    placeholder="ex. sig-p226"
                    value={newId}
                    onChange={(e) => setNewId(e.target.value)}
                    className="mt-1 min-h-[2.25rem] w-full rounded-lg border border-[#3e4c63] bg-[#0c0e12] px-3 py-1.5 text-xs text-[#f3f5f8]"
                  />
                </div>

                <div>
                  <label htmlFor={`${baseId}-cal`} className="block text-xs font-medium text-[#c5cdd8]">
                    Calibre *
                  </label>
                  <input
                    id={`${baseId}-cal`}
                    name="calibre"
                    type="text"
                    required
                    placeholder="ex. 9x19mm Parabellum"
                    value={newCalibre}
                    onChange={(e) => setNewCalibre(e.target.value)}
                    className="mt-1 min-h-[2.25rem] w-full rounded-lg border border-[#3e4c63] bg-[#0c0e12] px-3 py-1.5 text-xs text-[#f3f5f8]"
                  />
                </div>

                <div>
                  <label htmlFor={`${baseId}-cat`} className="block text-xs font-medium text-[#c5cdd8]">
                    Catégorie
                  </label>
                  <select
                    id={`${baseId}-cat`}
                    name="categorie"
                    value={newCatSlug}
                    onChange={(e) => setNewCatSlug(e.target.value)}
                    className="mt-1 min-h-[2.25rem] w-full rounded-lg border border-[#3e4c63] bg-[#0c0e12] px-3 py-1.5 text-xs text-[#f3f5f8]"
                  >
                    {categories.map((c) => (
                      <option key={c.slug} value={c.slug}>
                        {c.libelle}
                      </option>
                    ))}
                  </select>
                </div>

                <div>
                  <label htmlFor={`${baseId}-fab`} className="block text-xs font-medium text-[#c5cdd8]">
                    Fabricant
                  </label>
                  <input
                    id={`${baseId}-fab`}
                    name="fabricant"
                    type="text"
                    value={newFabricant}
                    onChange={(e) => setNewFabricant(e.target.value)}
                    className="mt-1 min-h-[2.25rem] w-full rounded-lg border border-[#3e4c63] bg-[#0c0e12] px-3 py-1.5 text-xs text-[#f3f5f8]"
                  />
                </div>

                <div>
                  <label htmlFor={`${baseId}-pays`} className="block text-xs font-medium text-[#c5cdd8]">
                    Pays d&apos;origine
                  </label>
                  <input
                    id={`${baseId}-pays`}
                    name="paysOrigine"
                    type="text"
                    value={newPays}
                    onChange={(e) => setNewPays(e.target.value)}
                    className="mt-1 min-h-[2.25rem] w-full rounded-lg border border-[#3e4c63] bg-[#0c0e12] px-3 py-1.5 text-xs text-[#f3f5f8]"
                  />
                </div>

                <div className="sm:col-span-2">
                  <label htmlFor={`${baseId}-glb`} className="block text-xs font-medium text-[#c5cdd8]">
                    Modèle 3D (.glb / .gltf ≤ 5 Mo)
                  </label>
                  <div className="mt-1 flex flex-wrap items-center gap-2">
                    <input
                      id={`${baseId}-glb`}
                      name="urlModele"
                      type="text"
                      value={newModelUrl}
                      onChange={(e) => setNewModelUrl(e.target.value)}
                      className="min-h-[2.25rem] min-w-0 flex-1 rounded-lg border border-[#3e4c63] bg-[#0c0e12] px-3 py-1.5 text-xs text-[#f3f5f8]"
                    />
                    <label
                      htmlFor={`${baseId}-glb-upload`}
                      className="inline-flex min-h-[2.25rem] cursor-pointer items-center rounded-lg border border-[#3e4c63] bg-[#191f29] px-3 py-1.5 text-xs font-medium text-cyan-200 transition hover:border-cyan-400"
                    >
                      Téléverser .glb
                    </label>
                    <input
                      id={`${baseId}-glb-upload`}
                      type="file"
                      accept=".glb,.gltf"
                      onChange={handleUploadGlb}
                      className="sr-only"
                    />
                  </div>
                </div>

                <div className="sm:col-span-2">
                  <label htmlFor={`${baseId}-resume`} className="block text-xs font-medium text-[#c5cdd8]">
                    Synthèse technique
                  </label>
                  <textarea
                    id={`${baseId}-resume`}
                    name="resume"
                    rows={2}
                    value={newResume}
                    onChange={(e) => setNewResume(e.target.value)}
                    className="mt-1 w-full rounded-lg border border-[#3e4c63] bg-[#0c0e12] px-3 py-1.5 text-xs text-[#f3f5f8]"
                  />
                </div>

                <div className="sm:col-span-2 flex justify-end">
                  <button
                    type="submit"
                    disabled={busy}
                    className="min-h-[2.25rem] rounded-lg bg-cyan-600 px-4 py-1.5 text-xs font-semibold text-white transition hover:bg-cyan-500 disabled:opacity-50"
                  >
                    Enregistrer la fiche
                  </button>
                </div>
              </form>

              <ul role="list" className="divide-y divide-[#283140]">
                {armes.map((a) => (
                  <li key={a.identifiant} className="flex items-center justify-between gap-3 py-2 text-xs">
                    <div className="min-w-0">
                      <span className="font-semibold text-[#f3f5f8]">{a.titre}</span>
                      <span className="ml-2 text-[#c5cdd8]">
                        {a.nomCategorie} • {a.calibre}
                      </span>
                    </div>
                    <button
                      type="button"
                      onClick={() => handleDelete(a.identifiant, a.titre)}
                      aria-label={`Supprimer ${a.titre}`}
                      title={`Supprimer ${a.titre}`}
                      className="inline-flex min-h-[2rem] min-w-[2rem] shrink-0 items-center justify-center rounded-md text-[#c5cdd8] transition hover:bg-rose-500/20 hover:text-rose-300"
                    >
                      <Trash2 className="h-3.5 w-3.5" aria-hidden="true" />
                    </button>
                  </li>
                ))}
              </ul>
            </div>
          )}
        </div>
      </div>
    </dialog>
  );
}
