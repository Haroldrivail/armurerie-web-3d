import { useState } from 'react';
import { catalogueData } from './data/catalogue';
import Viewer3D from './components/Viewer3D';

function ComposantNode({ comp }) {
  return (
    <li className="comp-item" style={{ marginLeft: `${(comp.niveauProfondeur - 1) * 14}px` }}>
      <div className="comp-header">
        <strong>{comp.nom}</strong>
        <span className="comp-meta">
          {comp.materiau} • {comp.poidsGrammes > 0 ? `${comp.poidsGrammes} g` : 'Poids N/C'}
        </span>
      </div>
      {comp.description && <p className="comp-desc">{comp.description}</p>}
      {comp.urlModeleSpecifique && (
        <span className="comp-model">Modèle dédié : {comp.urlModeleSpecifique}</span>
      )}
      {comp.aSousComposants && comp.sousPieces.length > 0 && (
        <ul className="comp-sublist">
          {comp.sousPieces.map((sc, idx) => (
            <ComposantNode key={idx} comp={sc} />
          ))}
        </ul>
      )}
    </li>
  );
}

export default function App() {
  const [selectedCat, setSelectedCat] = useState('all');
  const [search, setSearch] = useState('');
  const [selectedId, setSelectedId] = useState(
    catalogueData.armes.length > 0 ? catalogueData.armes.at(0).identifiant : null
  );

  const filteredArmes = catalogueData.armes.filter((arme) => {
    const matchCat = selectedCat === 'all' || arme.slugCategorie === selectedCat;
    const q = search.trim().toLowerCase();
    const matchSearch =
      !q ||
      arme.titre.toLowerCase().includes(q) ||
      arme.sousTitre.toLowerCase().includes(q);
    return matchCat && matchSearch;
  });

  const activeArme =
    filteredArmes.find((a) => a.identifiant === selectedId) || filteredArmes.at(0) || null;

  return (
    <div className="app-shell">
      <header className="topbar">
        <div>
          <h1>{catalogueData.titreSite}</h1>
          <p>{catalogueData.nbTotalArmes} référence(s) générée(s) via chaîne MDE (EMF / ATL / Acceleo)</p>
        </div>
        <input
          type="search"
          placeholder="Rechercher une arme ou un calibre..."
          value={search}
          onChange={(e) => setSearch(e.target.value)}
        />
      </header>

      <nav className="cat-bar">
        <button
          className={selectedCat === 'all' ? 'active' : ''}
          onClick={() => setSelectedCat('all')}
        >
          Toutes ({catalogueData.nbTotalArmes})
        </button>
        {catalogueData.categories.map((cat) => (
          <button
            key={cat.slug}
            className={selectedCat === cat.slug ? 'active' : ''}
            onClick={() => setSelectedCat(cat.slug)}
            title={cat.description}
          >
            {cat.libelle} ({cat.nbArmes})
          </button>
        ))}
      </nav>

      <main className="workspace">
        <aside className="sidebar">
          {filteredArmes.map((arme) => (
            <button
              key={arme.identifiant}
              className={`arme-card ${activeArme && activeArme.identifiant === arme.identifiant ? 'selected' : ''}`}
              onClick={() => setSelectedId(arme.identifiant)}
            >
              <span className="arme-cat">{arme.nomCategorie}</span>
              <strong>{arme.titre}</strong>
              <small>{arme.sousTitre}</small>
            </button>
          ))}
          {filteredArmes.length === 0 && <p className="empty">Aucune arme trouvée.</p>}
        </aside>

        {activeArme && (
          <section className="detail-panel">
            <div className="detail-header">
              <div>
                <span className="pill">{activeArme.nomCategorie}</span>
                <h2>{activeArme.titre}</h2>
                <p className="subtitle">{activeArme.sousTitre} • Origine : {activeArme.paysOrigine}</p>
              </div>
              <div className="kpis">
                <div><span>Poids total</span><strong>{activeArme.poidsTotalGrammes} g</strong></div>
                <div><span>Composants</span><strong>{activeArme.nbComposants}</strong></div>
              </div>
            </div>

            {activeArme.resume && <p className="resume">{activeArme.resume}</p>}

            <Viewer3D scene3D={activeArme.scene3D} titre={activeArme.titre} />

            <h3>Architecture des composants</h3>
            <ul className="comp-list">
              {activeArme.fichesComposants.map((comp, idx) => (
                <ComposantNode key={idx} comp={comp} />
              ))}
            </ul>
          </section>
        )}
      </main>
    </div>
  );
}
