// @vitest-environment jsdom
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { act, cleanup, fireEvent, render, screen } from '@testing-library/react';

vi.mock('three', async () => {
  const actual = await vi.importActual<typeof import('three')>('three');
  class MockWebGLRenderer {
    domElement = document.createElement('canvas');
    toneMapping = 0;
    toneMappingExposure = 1;
    outputColorSpace = '';
    setSize() {}
    setPixelRatio() {}
    render() {}
    dispose() {}
  }
  class MockPMREMGenerator {
    fromScene() {
      return { texture: { dispose() {} } };
    }
    dispose() {}
  }
  return {
    ...actual,
    WebGLRenderer: MockWebGLRenderer,
    PMREMGenerator: MockPMREMGenerator,
  };
});

vi.mock('three/examples/jsm/controls/OrbitControls.js', () => ({
  OrbitControls: class {
    target = { copy() {}, lerp() {} };
    enableDamping = true;
    dampingFactor = 0.07;
    autoRotate = false;
    autoRotateSpeed = 1.4;
    update() {}
    dispose() {}
  },
}));

vi.mock('three/examples/jsm/loaders/GLTFLoader.js', () => ({
  GLTFLoader: class {
    setDRACOLoader() {}
    load() {}
  },
}));

vi.mock('three/examples/jsm/loaders/DRACOLoader.js', () => ({
  DRACOLoader: class {
    setDecoderPath() {}
    dispose() {}
  },
}));

import Viewer3D from '../components/Viewer3D';
import { catalogueData } from '../generated/catalogue.generated';

const origGetContext = HTMLCanvasElement.prototype.getContext;
const origResizeObserver = globalThis.ResizeObserver;

beforeEach(() => {
  HTMLCanvasElement.prototype.getContext = vi.fn().mockReturnValue({}) as unknown as typeof origGetContext;
  globalThis.ResizeObserver = class {
    observe = vi.fn();
    unobserve = vi.fn();
    disconnect = vi.fn();
  } as unknown as typeof ResizeObserver;
});

afterEach(() => {
  cleanup();
  HTMLCanvasElement.prototype.getContext = origGetContext;
  globalThis.ResizeObserver = origResizeObserver;
  vi.useRealTimers();
});

describe('Viewer3D — Cadre d’arborescence flottant en survol (normal & plein écran)', () => {
  it('ouvre l’arborescence au survol y compris en plein écran, supporte l’épinglage et l’isolation', () => {
    vi.useFakeTimers();
    const glock = catalogueData.armes[0];
    const onSelect = vi.fn();
    const onHover = vi.fn();
    const onIsolate = vi.fn();
    const onBreadcrumb = vi.fn();

    const { container } = render(
      <Viewer3D
        arme={glock}
        selectedId={null}
        selectedComponent={null}
        hoveredId={null}
        inspectionStack={[]}
        onSelectComponent={onSelect}
        onHoverComponent={onHover}
        onIsolateComponent={onIsolate}
        onBreadcrumbNavigate={onBreadcrumb}
      />,
    );

    // Fermé par défaut tant qu'on ne survole pas
    expect(screen.queryByTestId('floating-tree-panel')).toBeNull();

    // Simuler le passage en plein écran natif sur le conteneur racine de Viewer3D
    const fsWrapper = container.firstElementChild!;
    Object.defineProperty(document, 'fullscreenElement', {
      configurable: true,
      value: fsWrapper,
    });
    act(() => {
      document.dispatchEvent(new Event('fullscreenchange'));
    });

    // En plein écran, le déclencheur d'arborescence est bien présent à l'intérieur de l'élément plein écran
    const triggerZone = screen.getByTestId('floating-tree-zone');
    expect(fsWrapper.contains(triggerZone)).toBe(true);

    // Survoler le déclencheur -> le cadre d'arborescence s'ouvre immédiatement en surimpression
    fireEvent.mouseEnter(triggerZone);
    const panel = screen.getByTestId('floating-tree-panel');
    expect(panel).toBeTruthy();
    expect(fsWrapper.contains(panel)).toBe(true);

    // Cliquer sur Isoler d'une pièce depuis le cadre en survol
    const percuteurRow = screen.getByText('Percuteur').closest('div.group')!;
    fireEvent.click(percuteurRow.querySelector('button[title="Isoler ce composant en 3D"]')!);
    expect(onIsolate).toHaveBeenCalledTimes(1);

    // Épingler le cadre : quitter le survol ne le ferme plus
    fireEvent.click(screen.getByRole('button', { name: /Épingler le cadre d’arborescence/i }));
    fireEvent.mouseLeave(panel);
    act(() => {
      vi.advanceTimersByTime(300);
    });
    expect(screen.queryByTestId('floating-tree-panel')).toBeTruthy();

    // Désépingler puis quitter le survol -> fermeture douce après le délai de grâce (180 ms)
    fireEvent.click(screen.getByRole('button', { name: /Désépingler le cadre d’arborescence/i }));
    fireEvent.mouseLeave(panel);
    act(() => {
      vi.advanceTimersByTime(220);
    });
    expect(screen.queryByTestId('floating-tree-panel')).toBeNull();

    // Nettoyage fullscreenElement
    Object.defineProperty(document, 'fullscreenElement', {
      configurable: true,
      value: null,
    });
  });
});
