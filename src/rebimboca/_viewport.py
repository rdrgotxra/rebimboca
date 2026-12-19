"""Present IFC surfaces with an internal orthographic camera."""

import asyncio

import pygfx as gfx
from rendercanvas.auto import RenderCanvas, loop

from ._materials import Palette
from ._meshes import Layout, by_surface
from ._view import select, selection

_DEFAULT_BACKGROUND = "white"

# Keep the presentation alive for View().show().
# [Estudo] Uma janela aberta precisa continuar viva mesmo se o usuário
# [Estudo] chamar View().show() sem guardar uma variável.
_open_viewports = set()


# [Estudo] A apresentação temporária usa a mesma lógica da janela.
# [Estudo] Copiar os pixels permite fechar o canvas antes de devolver a
# [Estudo] imagem.
def render(view, size):
    """Draw a temporary viewport without opening a desktop window."""
    import numpy as np
    from rendercanvas.offscreen import RenderCanvas as Offscreen

    viewport = Viewport(
        view, on_close=None, canvas=Offscreen(size=size, pixel_ratio=1)
    )
    try:
        viewport._canvas.request_draw(viewport._draw)
        return np.asarray(viewport._canvas.draw()).copy()
    finally:
        viewport.close()


# [Estudo] A View guarda a definição. Cada apresentação reúne a cena, a
# [Estudo] câmera, o controlador, a janela e os recursos de desenho.
class Viewport:
    """Own one canvas, its camera and the visible mesh layout."""

    def __init__(self, view, *, on_close, canvas=None):
        # [Estudo] A cena é a árvore que o renderer percorre. Fundo,
        # [Estudo] grupo de malhas e luzes são filhos da mesma raiz.
        self._scene = gfx.Scene()
        self._background = gfx.Background.from_color(
            view.resolve().get("background", _DEFAULT_BACKGROUND)
        )
        self._layout = Layout(key=by_surface)
        self._palette = Palette()
        self._has_content = False
        self._camera = gfx.OrthographicCamera()
        sun = gfx.DirectionalLight(intensity=2)
        sun.local.position = (3, -4, 8)
        self._scene.add(
            self._background,
            self._layout.group,
            gfx.AmbientLight(intensity=1.4),
            sun,
        )
        # [Estudo] Receber um canvas pronto permite usar o mesmo código
        # [Estudo] para os testes fora da tela e para a janela
        # [Estudo] interativa.
        self._canvas = (
            canvas
            if canvas is not None
            else RenderCanvas(size=(720, 540), title="Rebimboca")
        )
        self._on_close = on_close
        self._down = None
        try:
            self._renderer = gfx.WgpuRenderer(self._canvas)
            self._canvas.add_event_handler(self._release, "close")
            self._controller = None
            self._sync(view)
        except Exception:
            self.close()
            raise
        _open_viewports.add(self)

    # [Estudo] Ao pressionar o botão guardamos o ponto inicial. Ao
    # [Estudo] soltar, um deslocamento pequeno distingue um clique de
    # [Estudo] uma navegação.
    def _pointer(self, event):
        if event.type == "pointer_down":
            self._down = (event.x, event.y) if event.button == 1 else None
            return
        start, self._down = self._down, None
        if (
            not start
            or (start[0] - event.x) ** 2 + (start[1] - event.y) ** 2 > 16
        ):
            return
        info = event.pick_info
        # [Estudo] O renderer identifica a malha e a face. O layout faz
        # [Estudo] o caminho inverso do agrupamento até o elemento IFC.
        part = self._layout.pick(
            info.get("world_object"), info.get("face_index", -1)
        )
        element = part[0] if part is not None else None
        if element is None:
            select()
        elif "Shift" in event.modifiers:
            select(selection() ^ {element})
        else:
            select(element)

    # [Estudo] A próxima cena com conteúdo será reenquadrada. Uma
    # [Estudo] simples troca de cor deve preservar a observação.
    def reset_framing(self):
        """Fit again when the entire scene has been invalidated."""
        self._has_content = False

    # [Estudo] Este é o encontro dos dados geométricos com as intenções
    # [Estudo] visuais. Primeiro pedimos triângulos, depois materiais e
    # [Estudo] por fim malhas.
    def _sync(self, view):
        previous = self._has_content
        shapes = view._geometry.shapes(view.exclude)
        parts, appearances = self._palette.resolve(view, shapes, selection())
        self._layout.update(parts, appearances)
        self._has_content = bool(shapes)
        if appearances and (not previous or self._controller is None):
            self._camera.show_object(
                self._layout.group, view_dir=(-1, 1, -0.8), up=(0, 0, 1)
            )
            # [Estudo] Criar o controlador uma vez evita registrar
            # [Estudo] vários ouvintes para o mesmo gesto.
            if self._controller is None:
                self._controller = gfx.OrbitController(
                    self._camera, register_events=self._renderer
                )
                self._renderer.add_event_handler(
                    self._pointer, "pointer_down", "pointer_up"
                )

    # [Estudo] No notebook o canvas pode ser exibido como widget. O
    # [Estudo] shell já executa um loop de eventos. Um script comum
    # [Estudo] precisa iniciá-lo.
    def show(self):
        """Return a notebook widget or run a standalone desktop loop."""
        self._canvas.request_draw(self._draw)
        if hasattr(self._canvas, "_repr_mimebundle_"):
            return self._canvas
        try:
            asyncio.get_running_loop()
        except RuntimeError:
            loop.run()

    # [Estudo] O desenho usa a cena já reconciliada. Navegar pode
    # [Estudo] produzir vários quadros sem resolver novamente os Styles.
    def _draw(self):
        self._renderer.render(self._scene, self._camera)

    # [Estudo] Uma alteração de estado sincroniza a cena antes de
    # [Estudo] agendar o desenho. Até retirar o último elemento exige um
    # [Estudo] novo quadro.
    def update(self, view):
        """Reconcile meshes and schedule a redraw."""
        color = view.resolve().get("background", _DEFAULT_BACKGROUND)
        material = self._background.material
        changed = gfx.Color(color) != material.color_bottom_left
        if changed:
            material.set_colors(color)
        had_shapes = bool(self._layout.group.children)
        self._sync(view)
        if changed or had_shapes or self._has_content:
            self._canvas.request_draw()

    # [Estudo] O bloco finally garante a limpeza mesmo se o fechamento
    # [Estudo] do canvas falhar.
    def close(self):
        """Close through the same cleanup path as native events."""
        try:
            self._canvas.close()
        finally:
            self._release()

    # [Estudo] Removemos a referência forte à janela. Consumir o
    # [Estudo] callback uma única vez evita avisar a vista duas vezes
    # [Estudo] sobre o fechamento.
    def _release(self, event=None):
        _open_viewports.discard(self)
        self._layout.clear()
        self._palette = None
        callback, self._on_close = self._on_close, None
        if callback is not None:
            callback(self)
