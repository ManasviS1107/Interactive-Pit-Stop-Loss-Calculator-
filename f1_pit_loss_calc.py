import sys
import time
import threading
import numpy as np
import tkinter as tk
from tkinter import ttk
import matplotlib.pyplot as plt
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg

class PitStopLossCalculator:
    def __init__(self, root):
        self.root = root
        self.root.title("Pit-Wall Strategic Delta & Traffic Window Simulator")
        self.root.geometry("1250x820")
        self.root.configure(bg="#0b0b12")
        
        # State Control Parameters
        self.is_simulating = False
        self.current_lap = 1
        self.total_laps = 45
        self.sim_thread = None
        
        # Default Strategic Baselines
        self.pit_loss_duration = 22.5  # Typical pit lane entry-to-exit time penalty
        self.fresh_tire_advantage = 1.8 # Initial lap-time pace delta (Seconds)
        self.degradation_rate = 0.06     # Lap time loss per lap as rubber wears down
        
        self.setup_styles()
        self.create_layout()
        self.initialize_data_structures()
        self.render_graphics_canvas()

    def setup_styles(self):
        style = ttk.Style()
        style.theme_use('clam')
        style.configure('TFrame', background='#0b0b12')
        style.configure('TLabel', background='#0b0b12', foreground='#e1e1e6', font=('Segoe UI', 10))
        style.configure('Header.TLabel', font=('Segoe UI', 15, 'bold'), foreground='#FF1801')
        style.configure('Card.TFrame', background='#14141f', relief='flat')

    def create_layout(self):
        # Left Panel (Control Panel and Parameter Matrix)
        left_panel = ttk.Frame(self.root, width=320, style='TFrame', padding=20)
        left_panel.pack(side=tk.LEFT, fill=tk.Y)
        
        title = ttk.Label(left_panel, text="📟 PIT-STRATEGY ENGINE", style='Header.TLabel')
        title.pack(anchor=tk.W, pady=(0, 25))
        
        # Sliders for Strategic Calculations
        lbl_loss = ttk.Label(left_panel, text="Pit Lane Time Loss (Seconds):")
        lbl_loss.pack(anchor=tk.W, pady=(10, 2))
        self.slider_loss = tk.Scale(left_panel, from_=15.0, to=32.0, resolution=0.1, orient=tk.HORIZONTAL,
                                    bg="#14141f", fg="white", highlightthickness=0, bd=0, font=('Segoe UI', 9))
        self.slider_loss.set(self.pit_loss_duration)
        self.slider_loss.pack(fill=tk.X, pady=(0, 15))
        
        lbl_pace = ttk.Label(left_panel, text="Fresh Tire Pace Delta (s/lap):")
        lbl_pace.pack(anchor=tk.W, pady=(10, 2))
        self.slider_pace = tk.Scale(left_panel, from_=0.5, to=3.0, resolution=0.1, orient=tk.HORIZONTAL,
                                    bg="#14141f", fg="white", highlightthickness=0, bd=0, font=('Segoe UI', 9))
        self.slider_pace.set(self.fresh_tire_advantage)
        self.slider_pace.pack(fill=tk.X, pady=(0, 15))

        lbl_deg = ttk.Label(left_panel, text="Tire Degradation Factor:")
        lbl_deg.pack(anchor=tk.W, pady=(10, 2))
        self.slider_deg = tk.Scale(left_panel, from_=0.01, to=0.15, resolution=0.01, orient=tk.HORIZONTAL,
                                   bg="#14141f", fg="white", highlightthickness=0, bd=0, font=('Segoe UI', 9))
        self.slider_deg.set(self.degradation_rate)
        self.slider_deg.pack(fill=tk.X, pady=(0, 20))

        # Real-time Telemetry Metrics Monitor Box
        metrics_card = ttk.Frame(left_panel, style='Card.TFrame', padding=15)
        metrics_card.pack(fill=tk.X, pady=10)
        
        self.lbl_lap = tk.Label(metrics_card, text="LAP: 1 / 45", bg='#14141f', fg='#ffffff', font=('Segoe UI', 12, 'bold'))
        self.lbl_lap.pack(anchor=tk.W)
        
        self.lbl_gap = tk.Label(metrics_card, text="Gap to Traffic: --", bg='#14141f', fg='#A0A0AB', font=('Segoe UI', 10))
        self.lbl_gap.pack(anchor=tk.W, pady=(5, 0))
        
        self.lbl_verdict = tk.Label(metrics_card, text="WINDOW CLOSED", bg='#14141f', fg="#6E403C", font=('Segoe UI', 11, 'bold'))
        self.lbl_verdict.pack(anchor=tk.W, pady=(10, 0))

        # Action Activation Hardware Buttons
        self.btn_calc = tk.Button(left_panel, text="Simulate Pit Window Stint", command=self.toggle_simulation,
                                  bg="#B4544B", fg="white", activebackground="#8A524D", activeforeground="white",
                                  font=('Segoe UI', 11, 'bold'), relief='flat', padx=10, pady=10)
        self.btn_calc.pack(fill=tk.X, side=tk.BOTTOM, pady=15)

        # Right Panel (Render Graph Interface Canvas)
        self.right_panel = ttk.Frame(self.root, style='TFrame', padding=10)
        self.right_panel.pack(side=tk.RIGHT, fill=tk.BOTH, expand=True)

    def initialize_data_structures(self):
        """Generates the track positioning vectors for both your car and the target traffic stream."""
        self.laps_vector = np.arange(1, self.total_laps + 1)
        
        # Midfield Traffic Train position array (maintaining uniform pace)
        self.traffic_delta = np.zeros(self.total_laps)
        for i in range(self.total_laps):
            # Models a 4-car train spacing trailing behind by 18-26 seconds
            self.traffic_delta[i] = 20.0 + 3.0 * np.sin(i * 0.4)

    def render_graphics_canvas(self):
        self.fig, self.ax = plt.subplots(figsize=(9, 7), facecolor='#0b0b12')
        self.ax.set_facecolor('#0b0b12')
        
        # Pre-populate static reference plots
        self.traffic_line, = self.ax.plot([], [], color='#944545', linestyle='--', linewidth=2.5, label="Midfield Traffic Block Window")
        self.our_car_line, = self.ax.plot([], [], color='#487256', linewidth=4, label="Projected Net Stop Exit Position")
        
        # Drawing a clean shading block indicating the critical 'Traffic Pit Drop Box'
        self.fill_sector = None

        self.ax.axis('on')
        self.ax.set_xlim(1, self.total_laps)
        self.ax.set_ylim(-5, 40)
        
        # Grid lines styling
        self.ax.grid(color='#1c1c28', linestyle=':', linewidth=1)
        self.ax.set_xlabel("Stint Race Laps", color="#A0A0AB", fontsize=10, labelpad=10)
        self.ax.set_ylabel("Track Position Gap to Leader (Seconds)", color="#A0A0AB", fontsize=10, labelpad=10)
        
        # Strip white border spines
        for spine in self.ax.spines.values():
            spine.set_color('#1c1c28')
            
        self.ax.tick_params(colors='#A0A0AB', labelsize=9)
        self.ax.legend(facecolor='#14141f', edgecolor='none', labelcolor='white', loc='upper right')

        self.canvas = FigureCanvasTkAgg(self.fig, master=self.right_panel)
        self.canvas.get_tk_widget().pack(fill=tk.BOTH, expand=True)

    def recalculate_live_projections(self):
        """Processes parameter mathematical equations mapping out tire degradation timelines."""
        loss = self.slider_loss.get()
        advantage = self.slider_pace.get()
        deg = self.slider_deg.get()
        
        self.our_delta = np.zeros(self.total_laps)
        current_cumulative_loss = loss
        
        for i in range(self.total_laps):
            self.our_delta[i] = current_cumulative_loss
            # Degradation formula: delta performance decreases compound advantage over iterations
            current_lap_advantage = advantage - (i * deg)
            current_cumulative_loss -= max(-1.0, current_lap_advantage)

    def calculation_loop(self):
        while self.is_simulating:
            if self.current_lap <= self.total_laps:
                self.recalculate_live_projections()
                
                # Fetching localized array segments matching current index tracking position
                laps_segment = self.laps_vector[:self.current_lap]
                our_segment = self.our_delta[:self.current_lap]
                traffic_segment = self.traffic_delta[:self.current_lap]
                
                # Updating visual rendering objects instantly
                self.our_car_line.set_data(laps_segment, our_segment)
                self.traffic_line.set_data(laps_segment, traffic_segment)
                
                # Dynamically calculating window margins
                current_gap = our_segment[-1] - traffic_segment[-1]
                
                # Dispatching data variables up to user metrics readout panels safely
                self.root.after(0, self.update_gui_readout, self.current_lap, current_gap)
                self.root.after(0, self.canvas.draw_idle)
                
                self.current_lap += 1
                time.sleep(0.08) # Smooth high-speed calculation stream
            else:
                self.is_simulating = False
                self.root.after(0, self.reset_button_state)

    def update_gui_readout(self, lap, gap):
        self.lbl_lap.config(text=f"LAP DETECTED: {lap} / {self.total_laps}")
        self.lbl_gap.config(text=f"Exit Gap vs Traffic: {gap:+.2f}s")
        
        # Strategic criteria evaluation
        if gap < 0:
            self.lbl_verdict.config(text="🟩 CLEAN WINDOW: OVERCUT VIABLE", fg="#487256")
        else:
            self.lbl_verdict.config(text="🟥 BOX TRAFFIC TRAIN TRIGGERED", fg="#904545")

    def toggle_simulation(self):
        if self.is_simulating:
            self.is_simulating = False
            self.reset_button_state()
        else:
            self.is_simulating = True
            self.current_lap = 1
            self.btn_calc.config(text="Halt Pipeline Calculation", bg="#252530")
            self.sim_thread = threading.Thread(target=self.calculation_loop, daemon=True)
            self.sim_thread.start()

    def reset_button_state(self):
        self.btn_calc.config(text="Simulate Pit Window Stint", bg="#802C24")

if __name__ == "__main__":
    root = tk.Tk()
    app = PitStopLossCalculator(root)
    root.mainloop()