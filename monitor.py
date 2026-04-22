import cv2
import mediapipe as mp
import numpy as np
import time
import math
import csv
import os
import threading

class AttentionMonitor:
    def __init__(self):
        self.mp_face_mesh = mp.solutions.face_mesh
        self.face_mesh = self.mp_face_mesh.FaceMesh(
            max_num_faces=1,
            refine_landmarks=True,
            min_detection_confidence=0.5,
            min_tracking_confidence=0.5
        )
        self.cap = cv2.VideoCapture(0)
        
        # Metrics setup
        self.metrics = {
            "blink_count": 0,
            "yawn_count": 0,
            "lost_focus_count": 0,
            "lost_focus_duration": 0.0,
            "face_not_present_duration": 0.0,
            "status": "Active" # Active, Distracted, Away
        }
        
        # System State
        self.is_eye_closed = False
        self.is_yawning = False
        self.is_focused = True
        self.is_face_present = False
        
        self.focus_lost_timer_start = None
        self.face_lost_timer_start = None
        self.last_blink_time = time.time()
        self.SPOOF_TIME_THRESHOLD = 20.0 # seconds without blinking
        
        # Thresholds
        self.EAR_THRESHOLD = 0.22
        self.MAR_THRESHOLD = 0.6
        
        # Logging Setup
        self.log_file = 'attention_log.csv'
        self.logging_interval = 5.0 # seconds
        self._init_csv()
        
        self.is_running = True
        self.log_thread = threading.Thread(target=self._log_loop, daemon=True)
        self.log_thread.start()

    def _init_csv(self):
        if not os.path.exists(self.log_file):
            with open(self.log_file, mode='w', newline='') as file:
                writer = csv.writer(file)
                writer.writerow(['Timestamp', 'Status', 'Blink Count', 'Yawn Count', 'Lost Focus Count', 'Lost Focus Duration', 'Face Not Present Duration'])

    def _log_data(self):
        with open(self.log_file, mode='a', newline='') as file:
            writer = csv.writer(file)
            timestamp = time.strftime('%H:%M:%S')
            writer.writerow([
                timestamp,
                self.metrics["status"],
                self.metrics["blink_count"],
                self.metrics["yawn_count"],
                self.metrics["lost_focus_count"],
                round(self.metrics["lost_focus_duration"], 1),
                round(self.metrics["face_not_present_duration"], 1)
            ])

    def _log_loop(self):
        while self.is_running:
            time.sleep(self.logging_interval)
            self._log_data()

    def _euclidean_distance(self, pt1, pt2):
        return np.linalg.norm(np.array(pt1) - np.array(pt2))

    def _calculate_ear(self, eye_pts):
        v1 = self._euclidean_distance(eye_pts[1], eye_pts[5])
        v2 = self._euclidean_distance(eye_pts[2], eye_pts[4])
        h = self._euclidean_distance(eye_pts[0], eye_pts[3])
        return (v1 + v2) / (2.0 * h) if h > 0 else 0

    def _calculate_mar(self, mouth_pts):
        v = self._euclidean_distance(mouth_pts[1], mouth_pts[3]) # top to bottom
        h = self._euclidean_distance(mouth_pts[0], mouth_pts[2]) # left to right
        return v / h if h > 0 else 0

    def get_frame(self):
        success, image = self.cap.read()
        if not success:
            return None
            
        current_time = time.time()
        
        # To improve performance, optionally mark the image as not writeable to
        # pass by reference.
        image.flags.writeable = False
        image_rgb = cv2.cvtColor(image, cv2.COLOR_BGR2RGB)
        results = self.face_mesh.process(image_rgb)

        # Draw the face mesh annotations on the image.
        image.flags.writeable = True
        img_h, img_w, img_c = image.shape
        
        if results.multi_face_landmarks:
            if not self.is_face_present:
                self.is_face_present = True
                if self.face_lost_timer_start is not None:
                    # Update duration one last time
                    self.metrics["face_not_present_duration"] += current_time - self.face_lost_timer_start
                    self.face_lost_timer_start = None
                    
            self.metrics["status"] = "Active"
            
            face_landmarks = results.multi_face_landmarks[0]
            
            # --- Blink Detection (EAR) ---
            left_eye_indices = [33, 160, 158, 133, 153, 144]
            right_eye_indices = [362, 385, 387, 263, 373, 380]
            
            left_eye_pts = [(face_landmarks.landmark[i].x * img_w, face_landmarks.landmark[i].y * img_h) for i in left_eye_indices]
            right_eye_pts = [(face_landmarks.landmark[i].x * img_w, face_landmarks.landmark[i].y * img_h) for i in right_eye_indices]
            
            ear = (self._calculate_ear(left_eye_pts) + self._calculate_ear(right_eye_pts)) / 2.0
            
            if ear < self.EAR_THRESHOLD:
                if not self.is_eye_closed:
                    self.is_eye_closed = True
                    self.metrics["blink_count"] += 1
                    self.last_blink_time = current_time # Reset timer
            else:
                self.is_eye_closed = False

            # --- Yawn Detection (MAR) ---
            # Inner mouth landmarks: 78 (left), 13 (top), 308 (right), 14 (bottom)
            mouth_indices = [78, 13, 308, 14]
            mouth_pts = [(face_landmarks.landmark[i].x * img_w, face_landmarks.landmark[i].y * img_h) for i in mouth_indices]
            mar = self._calculate_mar(mouth_pts)
            
            if mar > self.MAR_THRESHOLD:
                if not self.is_yawning:
                    self.is_yawning = True
                    self.metrics["yawn_count"] += 1
            else:
                self.is_yawning = False

            # --- Head Pose Estimation (Focus Tracking using 2D Ratios) ---
            p_nose = np.array([face_landmarks.landmark[1].x * img_w, face_landmarks.landmark[1].y * img_h])
            p_left = np.array([face_landmarks.landmark[234].x * img_w, face_landmarks.landmark[234].y * img_h])
            p_right = np.array([face_landmarks.landmark[454].x * img_w, face_landmarks.landmark[454].y * img_h])
            p_top = np.array([face_landmarks.landmark[168].x * img_w, face_landmarks.landmark[168].y * img_h])
            p_chin = np.array([face_landmarks.landmark[152].x * img_w, face_landmarks.landmark[152].y * img_h])
            
            face_width = self._euclidean_distance(p_left, p_right)
            nose_pos = self._euclidean_distance(p_left, p_nose) / face_width if face_width > 0 else 0.5
            
            dist_top = self._euclidean_distance(p_nose, p_top)
            dist_chin = self._euclidean_distance(p_nose, p_chin)
            pitch_ratio = dist_top / dist_chin if dist_chin > 0 else 1.0
            
            # Print to console for debugging purposes
            print(f"Yaw ratio: {nose_pos:.2f}, Pitch ratio: {pitch_ratio:.2f}", flush=True)
            
            is_distracted = False
            if nose_pos < 0.35 or nose_pos > 0.65:
                is_distracted = True
            if pitch_ratio < 0.6 or pitch_ratio > 1.6:
                is_distracted = True
            
            # Check if focused
            if is_distracted:
                if self.is_focused:
                    self.is_focused = False
                    self.metrics["lost_focus_count"] += 1
                    self.focus_lost_timer_start = current_time
                self.metrics["status"] = "Distracted"
                # Accumulate duration
                self.metrics["lost_focus_duration"] += current_time - self.focus_lost_timer_start
                self.focus_lost_timer_start = current_time
            else:
                if not self.is_focused:
                    self.is_focused = True
                    self.focus_lost_timer_start = None
                    
            # Draw facial keypoints for visualization (Nose, left, right, top, chin)
            for pt in [p_nose, p_left, p_right, p_top, p_chin]:
                cv2.circle(image, (int(pt[0]), int(pt[1])), 2, (0, 255, 255), -1)

            # --- Anti-Spoof/Sleep Check ---
            if current_time - self.last_blink_time > self.SPOOF_TIME_THRESHOLD:
                self.metrics["status"] = "Spoof/Sleep"

        else:
            # Face not present
            if self.is_face_present:
                self.is_face_present = False
                self.face_lost_timer_start = current_time
            self.metrics["status"] = "Away"
            
            if self.face_lost_timer_start is not None:
                self.metrics["face_not_present_duration"] += current_time - self.face_lost_timer_start
                self.face_lost_timer_start = current_time # step it forward

        # Encode frame to JPEG
        ret, buffer = cv2.imencode('.jpg', image)
        frame = buffer.tobytes()
        return frame

    def get_metrics(self):
        return {
            "blinkCount": self.metrics["blink_count"],
            "yawnCount": self.metrics["yawn_count"],
            "lostFocusCount": self.metrics["lost_focus_count"],
            "lostFocusDuration": round(self.metrics["lost_focus_duration"], 1),
            "faceNotPresentDuration": round(self.metrics["face_not_present_duration"], 1),
            "status": self.metrics["status"]
        }

    def __del__(self):
        self.is_running = False
        if hasattr(self, 'cap'):
            self.cap.release()
