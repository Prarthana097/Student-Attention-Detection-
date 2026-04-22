from flask import Flask, render_template, Response, jsonify, send_file
import os
from monitor import AttentionMonitor
import threading
import time

app = Flask(__name__)
monitor = AttentionMonitor()

def gen_frames():
    while True:
        frame = monitor.get_frame()
        if frame is not None:
            yield (b'--frame\r\n'
                   b'Content-Type: image/jpeg\r\n\r\n' + frame + b'\r\n')
        else:
            time.sleep(0.1)

@app.route('/')
def index():
    return render_template('index.html')

@app.route('/video_feed')
def video_feed():
    return Response(gen_frames(), mimetype='multipart/x-mixed-replace; boundary=frame')

@app.route('/metrics')
def metrics():
    return jsonify(monitor.get_metrics())

@app.route('/download-log')
def download_log():
    log_path = os.path.join(app.root_path, 'attention_log.csv')
    if os.path.exists(log_path):
        return send_file(log_path, as_attachment=True)
    return "Log file not found", 404

if __name__ == '__main__':
    app.run(debug=True, threaded=True, use_reloader=False)
