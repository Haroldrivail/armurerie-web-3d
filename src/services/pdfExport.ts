import jsPDF from 'jspdf';
import autoTable from 'jspdf-autotable';
import type { PageDetailArme } from '../types/armurerie';
import { flattenComponents } from '../utils/componentTree';

export function exportArmePdf(arme: PageDetailArme): void {
  const doc = new jsPDF({ orientation: 'portrait', unit: 'mm', format: 'a4' });

  // Bandeau titre
  doc.setFillColor(15, 23, 42);
  doc.rect(0, 0, 210, 28, 'F');
  doc.setTextColor(56, 189, 248);
  doc.setFontSize(10);
  doc.text('ARMURERIE 3D ENSPD — FICHE TECHNIQUE ENCYCLOPÉDIQUE', 14, 10);

  doc.setTextColor(255, 255, 255);
  doc.setFontSize(18);
  doc.text(arme.titre, 14, 19);
  doc.setFontSize(10);
  doc.setTextColor(203, 213, 225);
  doc.text(`${arme.nomCategorie} • ${arme.sousTitre} • ${arme.paysOrigine}`, 14, 24.5);

  // Caractéristiques générales
  doc.setTextColor(15, 23, 42);
  doc.setFontSize(12);
  doc.text('Caractéristiques générales', 14, 38);

  const specs = [
    ['Calibre', arme.calibre, 'Fabricant', arme.fabricant || 'Non précisé'],
    ['Pays d\'origine', arme.paysOrigine, 'Année d\'introduction', arme.anneeIntroduction ? String(arme.anneeIntroduction) : 'N/C'],
    ['Longueur totale', arme.longueurMm ? `${arme.longueurMm} mm` : 'N/C', 'Capacité', arme.capaciteChargeur ? `${arme.capaciteChargeur} coups` : 'N/C'],
    ['Portée efficace', arme.porteeEfficaceM ? `${arme.porteeEfficaceM} m` : 'N/C', 'Cadence théorique', arme.cadenceTirCpm ? `${arme.cadenceTirCpm} cpm` : 'N/C'],
    ['Masse composants', `${arme.poidsTotalGrammes} g`, 'Nb composants', String(arme.nbComposants)],
  ];

  autoTable(doc, {
    startY: 42,
    body: specs,
    theme: 'grid',
    styles: { fontSize: 8.5, cellPadding: 2.2 },
    columnStyles: {
      0: { fontStyle: 'bold', fillColor: [241, 245, 249], cellWidth: 34 },
      1: { cellWidth: 60 },
      2: { fontStyle: 'bold', fillColor: [241, 245, 249], cellWidth: 34 },
      3: { cellWidth: 54 },
    },
  });

  const afterSpecsY = (doc as unknown as { lastAutoTable: { finalY: number } }).lastAutoTable.finalY + 6;
  doc.setFontSize(9.5);
  doc.setTextColor(51, 65, 85);
  const sysText = `Système : ${arme.systemeFonctionnement || 'Non précisé'}\n${arme.resume}`;
  const wrapped = doc.splitTextToSize(sysText, 182);
  doc.text(wrapped, 14, afterSpecsY);

  const tableStartY = afterSpecsY + wrapped.length * 4.5 + 6;
  doc.setFontSize(12);
  doc.setTextColor(15, 23, 42);
  doc.text('Architecture hiérarchique des composants', 14, tableStartY);

  const flat = flattenComponents(arme.fichesComposants);
  const rows = flat.map((c) => [
    `${'  '.repeat(Math.max(0, c.niveauProfondeur - 1))}${c.niveauProfondeur > 1 ? '↳ ' : ''}${c.nom}`,
    `Niv. ${c.niveauProfondeur}`,
    c.materiau,
    `${c.poidsGrammes} g`,
    c.description || c.fonctionTechnique || '-',
  ]);

  autoTable(doc, {
    startY: tableStartY + 4,
    head: [['Composant', 'Niveau', 'Matériau', 'Masse', 'Description technique']],
    body: rows,
    theme: 'striped',
    headStyles: { fillColor: [15, 23, 42], textColor: [248, 250, 252] },
    styles: { fontSize: 8, cellPadding: 2.2 },
    columnStyles: {
      0: { cellWidth: 46, fontStyle: 'bold' },
      1: { cellWidth: 16 },
      2: { cellWidth: 34 },
      3: { cellWidth: 18 },
      4: { cellWidth: 68 },
    },
  });

  doc.setFontSize(7.5);
  doc.setTextColor(100, 116, 139);
  doc.text(
    'Document à vocation exclusivement académique et encyclopédique (ENSPD — Ingénierie des Modèles). Aucune valeur commerciale.',
    14,
    288,
  );

  doc.save(`fiche-${arme.identifiant}.pdf`);
}
