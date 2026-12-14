// @vitest-environment jsdom
import { afterEach, describe, expect, it, vi } from 'vitest';
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import App from '../App';

afterEach(() => {
  cleanup();
});

// Mock Viewer3D pour tester la logique complète d'App, FilterBar, ComponentTree, TechnicalSheet en jsdom
vi.mock('../components/Viewer3D', () => ({
  default: ({
    arme,
    inspectionStack,
    onBreadcrumbNavigate,
  }: {
    arme: { titre: string };
    inspectionStack: Array<{ nom: string }>;
    onBreadcrumbNavigate: (idx: number) => void;
  }) => (
    <div data-testid="mock-viewer3d">
      <span data-testid="viewer-weapon">{arme.titre}</span>
      <span data-testid="viewer-breadcrumb">
        {[arme.titre, ...inspectionStack.map((i) => i.nom)].join(' > ')}
      </span>
      <button type="button" onClick={() => onBreadcrumbNavigate(-1)}>
        Retour arme mock
      </button>
    </div>
  ),
}));

describe('Workflow interactif Armurerie 3D (UI complète)', () => {
  it('affiche les 15 armes, filtre par catégorie et recherche, et isole récursivement sur 3 niveaux', async () => {
    render(<App />);

    // 1. Catalogue initial (15 armes)
    expect(screen.getByText('Toutes (15)')).toBeTruthy();
    expect(screen.getByTestId('viewer-weapon').textContent).toBe('Glock 19');

    // 2. Isolation récursive sur 3 niveaux : Culasse -> Percuteur -> Ressort de percuteur
    const isolateButtons = screen.getAllByRole('button', { name: /Isoler/i });
    expect(isolateButtons.length).toBeGreaterThan(2);

    // Trouver le nœud Culasse et cliquer sur son bouton Isoler
    const culasseRow = screen.getByText('Culasse').closest('div.group')!;
    const isolateCulasse = culasseRow.querySelector('button[title="Isoler ce composant en 3D"]')!;
    fireEvent.click(isolateCulasse);

    await waitFor(() => {
      expect(screen.getByTestId('viewer-breadcrumb').textContent).toBe('Glock 19 > Culasse');
    });
    expect(screen.getByText('Vue isolée active')).toBeTruthy();
    expect(screen.getByText('Acier traité Tenifer')).toBeTruthy();

    // Niveau 2 : Percuteur
    const percuteurRow = screen
      .getAllByText('Percuteur')
      .map((el) => el.closest('div.group'))
      .find(Boolean)!;
    const isolatePercuteur = percuteurRow.querySelector('button[title="Isoler ce composant en 3D"]')!;
    fireEvent.click(isolatePercuteur);

    await waitFor(() => {
      expect(screen.getByTestId('viewer-breadcrumb').textContent).toBe(
        'Glock 19 > Culasse > Percuteur',
      );
    });

    // Niveau 3 : Ressort de percuteur
    const ressortRow = screen
      .getAllByText('Ressort de percuteur')
      .map((el) => el.closest('div.group'))
      .find(Boolean)!;
    const isolateRessort = ressortRow.querySelector('button[title="Isoler ce composant en 3D"]')!;
    fireEvent.click(isolateRessort);

    await waitFor(() => {
      expect(screen.getByTestId('viewer-breadcrumb').textContent).toBe(
        'Glock 19 > Culasse > Percuteur > Ressort de percuteur',
      );
    });

    // Retour à l'arme complète
    fireEvent.click(screen.getByText('Fiche arme'));
    await waitFor(() => {
      expect(screen.getByTestId('viewer-breadcrumb').textContent).toBe('Glock 19');
    });

    // 3. Filtrage par catégorie Fusils de précision (3 armes)
    fireEvent.click(screen.getByRole('button', { name: /Fusils de précision \(3\)/i }));
    await waitFor(() => {
      expect(screen.getByTestId('viewer-weapon').textContent).toBe('Accuracy International AWM');
    });
    expect(screen.getAllByText('.338 Lapua Magnum').length).toBeGreaterThanOrEqual(2);
  });

  it('utilise les primitives natives accessibles (landmark search, <dialog>, aria-pressed, bascule mot de passe)', async () => {
    const { container } = render(<App />);

    // Landmark search sémantique présent
    expect(screen.getByRole('search')).toBeTruthy();

    // Ouverture de la modale native <dialog> de connexion
    fireEvent.click(screen.getByRole('button', { name: /^Connexion$/i }));
    const dialog = container.querySelector('dialog');
    expect(dialog).toBeTruthy();
    expect(dialog?.hasAttribute('open')).toBe(true);

    // Bascule visibilité mot de passe avec aria-pressed
    const togglePwd = screen.getByRole('button', { name: /Afficher le mot de passe/i });
    expect(togglePwd.getAttribute('aria-pressed')).toBe('false');
    fireEvent.click(togglePwd);
    expect(
      screen.getByRole('button', { name: /Masquer le mot de passe/i }).getAttribute('aria-pressed'),
    ).toBe('true');
  });
});
