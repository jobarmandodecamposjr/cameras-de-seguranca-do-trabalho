import os
import tkinter as tk
from tkinter import filedialog, messagebox
import cv2
from PIL import Image, ImageTk

# Tenta importar a biblioteca de Arrastar e Soltar (Drag and Drop) para Windows
try:
    import windnd
    DRAG_DROP_SUPPORTED = True
except ImportError:
    DRAG_DROP_SUPPORTED = False


class VideoCreatorApp:

    def __init__(self, root):
        self.root = root
        self.root.title("Gerador e Reprodutor de Vídeo")
        self.root.geometry("800x800")
        self.root.minimum_size = (600, 500)  # Garante um tamanho mínimo para a janela
        
        # Define a cor de fundo escura para a janela principal
        self.root.configure(bg="#121212")

        # Variáveis de controle
        self.image_paths = []
        self.loaded_folders = []
        self.current_frame_idx = 0
        self.is_playing = False
        self.aspect_ratio = 4 / 3  # Proporção padrão inicial (4:3)
        self.video_dims = (640, 480)
        
        # Cache em memória limitado para evitar atingir o limite de GDI Handles do Windows (~10k)
        self.image_cache = {}
        self.max_cache_size = 500  # Mantém até 500 imagens prontas em cache para reprodução fluida

        self.setup_ui()
        self.setup_drag_and_drop()

    def setup_ui(self):
        # Contêiner do vídeo expandido ao máximo com margens mínimas (ajustado pady para o topo)
        self.video_container = tk.Frame(self.root, bg="black")
        self.video_container.pack(fill=tk.BOTH, expand=True, padx=5, pady=(10, 2))

        # Tela de exibição (Label) centralizada dentro do contêiner expandido
        self.canvas = tk.Label(self.video_container, bg="black")
        self.canvas.place(relx=0.5, rely=0.5, anchor=tk.CENTER)

        # Label de instrução inicial de Drag & Drop (com fundo preto no centro)
        self.lbl_drag_instruction = tk.Label(
            self.video_container,
            text="Arraste e solte várias pastas ou fotos aqui\n(Selecione no Windows com Ctrl/Shift e arraste)",
            font=("Arial", 13, "bold"),
            fg="#888888",
            bg="black",
            justify=tk.CENTER
        )
        self.lbl_drag_instruction.place(relx=0.5, rely=0.5, anchor=tk.CENTER)

        # Vincula o evento de redimensionamento do contêiner
        self.video_container.bind("<Configure>", self.on_container_resize)

        # Frame inferior compacto para os Sliders (Linha do Tempo e Velocidade) com fundo escuro
        sliders_frame = tk.Frame(self.root, bg="#121212")
        sliders_frame.pack(fill=tk.X, padx=10, pady=2)

        # Linha do Tempo (Slider) estilizada para o tema escuro
        self.timeline = tk.Scale(
            sliders_frame,
            from_=0,
            to=100,
            orient=tk.HORIZONTAL,
            label="Linha do Tempo (Progresso)",
            command=self.on_slider_move,
            bg="#121212",
            fg="#e0e0e0",
            troughcolor="#1e1e1e",
            activebackground="#2196F3",
            highlightthickness=0,
            font=("Arial", 9)
        )
        self.timeline.pack(fill=tk.X, side=tk.TOP, pady=1)

        # Slider para Controle de Velocidade (FPS) estilizado para o tema escuro
        self.fps_scale = tk.Scale(
            sliders_frame,
            from_=1,
            to=30,
            orient=tk.HORIZONTAL,
            label="Velocidade de Reprodução (Quadros por Segundo - FPS)",
            bg="#121212",
            fg="#e0e0e0",
            troughcolor="#1e1e1e",
            activebackground="#2196F3",
            highlightthickness=0,
            font=("Arial", 9)
        )
        self.fps_scale.set(10)  # Velocidade padrão de 10 FPS (100ms por foto)
        self.fps_scale.pack(fill=tk.X, side=tk.TOP, pady=1)

        # Frame compacto para os botões de controle de reprodução com fundo escuro
        control_frame = tk.Frame(self.root, bg="#121212")
        control_frame.pack(pady=(2, 10))

        # Botão Voltar (Anterior) estilizado para o tema escuro
        self.btn_prev = tk.Button(
            control_frame,
            text="⏮ Anterior",
            width=10,
            command=self.prev_frame,
            state=tk.DISABLED,
            bg="#212121",
            fg="#ffffff",
            activebackground="#333333",
            activeforeground="#ffffff",
            disabledforeground="#444444",
            highlightthickness=0,
            relief=tk.FLAT
        )
        self.btn_prev.pack(side=tk.LEFT, padx=5)

        # Botão Play estilizado para o tema escuro
        self.btn_play = tk.Button(
            control_frame,
            text="▶ Play",
            width=10,
            command=self.play_video,
            state=tk.DISABLED,
            bg="#212121",
            fg="#ffffff",
            activebackground="#333333",
            activeforeground="#ffffff",
            disabledforeground="#444444",
            highlightthickness=0,
            relief=tk.FLAT
        )
        self.btn_play.pack(side=tk.LEFT, padx=5)

        # Botão Pause estilizado para o tema escuro
        self.btn_pause = tk.Button(
            control_frame,
            text="⏸ Pause",
            width=10,
            command=self.pause_video,
            state=tk.DISABLED,
            bg="#212121",
            fg="#ffffff",
            activebackground="#333333",
            activeforeground="#ffffff",
            disabledforeground="#444444",
            highlightthickness=0,
            relief=tk.FLAT
        )
        self.btn_pause.pack(side=tk.LEFT, padx=5)

        # Botão Avançar (Próximo) estilizado para o tema escuro
        self.btn_next = tk.Button(
            control_frame,
            text="⏭ Próximo",
            width=10,
            command=self.next_frame,
            state=tk.DISABLED,
            bg="#212121",
            fg="#ffffff",
            activebackground="#333333",
            activeforeground="#ffffff",
            disabledforeground="#444444",
            highlightthickness=0,
            relief=tk.FLAT
        )
        self.btn_next.pack(side=tk.LEFT, padx=5)

    def setup_drag_and_drop(self):
        # Se a biblioteca windnd estiver disponível, ativa o receptor de arquivos arrastados
        if DRAG_DROP_SUPPORTED:
            windnd.hook_dropfiles(self.root, func=self.on_files_dragged)
        else:
            # Caso contrário, exibe o aviso sobre a falta da dependência diretamente na tela inicial
            self.lbl_drag_instruction.config(
                text="Arraste e solte várias pastas ou fotos aqui\n"
                     "(Selecione no Windows com Ctrl/Shift e arraste)\n\n"
                     "Dica: Instale a biblioteca 'windnd' (pip install windnd) para ativar Drag & Drop!"
            )

    def on_files_dragged(self, files):
        # Processa as pastas ou imagens arrastadas do Windows Explorer
        items = [f.decode("ansi") if isinstance(f, bytes) else f for f in files]
        
        valid_folders = [f for f in items if os.path.isdir(f)]
        valid_files = [f for f in items if os.path.isfile(f) and f.lower().endswith((".png", ".jpg", ".jpeg", ".bmp"))]

        if not valid_folders and not valid_files:
            messagebox.showwarning("Aviso", "Nenhuma foto ou pasta válida foi arrastada.")
            return

        self.process_items(folders=valid_folders, files=valid_files)

    def process_items(self, folders, files):
        valid_extensions = (".png", ".jpg", ".jpeg", ".bmp")
        added_new_images = False
        new_images_list = []

        # Ordena as listas de entrada para processamento consistente
        files = sorted(files, key=lambda x: x.lower())
        folders = sorted(folders, key=lambda x: x.lower())

        # 1. Processa arquivos de imagem diretamente selecionados/arrastados
        for f in files:
            if f not in self.image_paths:
                new_images_list.append(f)

        # 2. Processa pastas arrastadas (com arquivos internos também ordenados)
        for folder in folders:
            if folder in self.loaded_folders:
                continue
            try:
                folder_images = [
                    os.path.join(folder, f)
                    for f in sorted(os.listdir(folder))
                    if f.lower().endswith(valid_extensions)
                ]
                for f_img in folder_images:
                    if f_img not in self.image_paths and f_img not in new_images_list:
                        new_images_list.append(f_img)
                self.loaded_folders.append(folder)
            except Exception:
                continue

        if new_images_list:
            # Junta as fotos novas
            self.image_paths.extend(new_images_list)
            
            # Ordena a lista completa final em ordem alfabética case-insensitive pelo caminho
            self.image_paths.sort(key=lambda x: x.lower())
            
            # Define proporção de aspecto base baseada na primeira imagem da nova lista ordenada
            first_img = cv2.imread(self.image_paths[0])
            if first_img is not None:
                h, w, _ = first_img.shape
                self.aspect_ratio = w / h
                
            added_new_images = True
            
            # Limpa o cache para recriar com as imagens ordenadas
            self.image_cache.clear()

        if not added_new_images:
            messagebox.showinfo(
                "Informação", 
                "Nenhuma nova imagem válida foi adicionada."
            )
            return

        # Oculta a label de instruções se existirem imagens
        if self.image_paths:
            self.lbl_drag_instruction.place_forget()

        # Configurar ou atualizar a linha do tempo (Timeline)
        self.timeline.config(to=len(self.image_paths) - 1)
        
        # Ativar botões de controle
        self.btn_play.config(state=tk.NORMAL)
        self.btn_pause.config(state=tk.NORMAL)
        self.btn_prev.config(state=tk.NORMAL)
        self.btn_next.config(state=tk.NORMAL)
        
        # Redimensionar e mostrar o frame atual
        self.recalculate_dimensions()
        self.show_frame(self.current_frame_idx)

    def on_container_resize(self, event):
        # Limpa o cache das imagens redimensionadas pois o tamanho do ecrã mudou
        self.image_cache.clear()
        self.recalculate_dimensions()
        self.show_frame(self.current_frame_idx)

    def recalculate_dimensions(self):
        # Obtém o tamanho atual disponível no contêiner preto
        container_w = self.video_container.winfo_width()
        container_h = self.video_container.winfo_height()

        # Evita cálculo com valores inválidos na inicialização
        if container_w <= 1 or container_h <= 1:
            return

        # Calcula o tamanho ideal mantendo a proporção da imagem
        w = container_w
        h = int(w / self.aspect_ratio)

        if h > container_h:
            h = container_h
            w = int(h * self.aspect_ratio)

        # Define as novas dimensões de renderização (com limite mínimo de 1 pixel)
        self.video_dims = (max(1, w), max(1, h))

    def show_frame(self, index):
        if not self.image_paths or index >= len(self.image_paths):
            return

        # Se a imagem já estiver processada em cache
        if index in self.image_cache:
            # Move o item para o final do dicionário (indica que foi usado recentemente)
            img_tk = self.image_cache.pop(index)
            self.image_cache[index] = img_tk
        else:
            # Carrega a imagem com OpenCV
            img = cv2.imread(self.image_paths[index])
            if img is None:
                return

            # Redimensiona de acordo com o tamanho dinâmico calculado
            img = cv2.resize(img, self.video_dims)

            # Converte BGR (OpenCV) para RGB (Tkinter/Pillow)
            img_rgb = cv2.cvtColor(img, cv2.COLOR_BGR2RGB)
            img_pil = Image.fromarray(img_rgb)
            img_tk = ImageTk.PhotoImage(image=img_pil)
            
            # Armazena no cache ordenado
            self.image_cache[index] = img_tk
            
            # Se estourar o limite máximo do cache, remove o item menos utilizado (primeiro do dict)
            if len(self.image_cache) > self.max_cache_size:
                first_key = next(iter(self.image_cache))
                del self.image_cache[first_key]

        # Atualiza o canvas
        self.canvas.config(image=img_tk)
        self.canvas.image = img_tk

    def update_video_loop(self):
        if not self.is_playing:
            return

        if self.current_frame_idx < len(self.image_paths) - 1:
            self.current_frame_idx += 1
            self.timeline.set(self.current_frame_idx)
            self.show_frame(self.current_frame_idx)
            
            # Calcula o intervalo dinamicamente com base no slider de FPS escolhido pelo usuário
            fps = self.fps_scale.get()
            interval_ms = int(1000 / fps)
            
            self.root.after(interval_ms, self.update_video_loop)
        else:
            self.is_playing = False

    def play_video(self):
        if not self.is_playing and self.image_paths:
            if self.current_frame_idx >= len(self.image_paths) - 1:
                self.current_frame_idx = 0
            self.is_playing = True
            self.update_video_loop()

    def pause_video(self):
        self.is_playing = False

    def prev_frame(self):
        # Retrocede 1 frame, parando a reprodução automática se estiver ativa
        if self.image_paths:
            self.pause_video()
            if self.current_frame_idx > 0:
                self.current_frame_idx -= 1
                self.timeline.set(self.current_frame_idx)
                self.show_frame(self.current_frame_idx)

    def next_frame(self):
        # Avança 1 frame, parando a reprodução automática se estiver ativa
        if self.image_paths:
            self.pause_video()
            if self.current_frame_idx < len(self.image_paths) - 1:
                self.current_frame_idx += 1
                self.timeline.set(self.current_frame_idx)
                self.show_frame(self.current_frame_idx)

    def on_slider_move(self, val):
        # Atualiza o frame atual baseado no arrastar da linha do tempo
        if self.image_paths:
            self.current_frame_idx = int(val)
            self.show_frame(self.current_frame_idx)


if __name__ == "__main__":
    root = tk.Tk()
    app = VideoCreatorApp(root)
    root.mainloop()