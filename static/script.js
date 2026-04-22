document.addEventListener('DOMContentLoaded', () => {
    
    // UI Elements
    const elements = {
        blinkCount: document.getElementById('blinkCount'),
        yawnCount: document.getElementById('yawnCount'),
        lostFocusCount: document.getElementById('lostFocusCount'),
        lostFocusDuration: document.getElementById('lostFocusDuration'),
        faceNotPresentDuration: document.getElementById('faceNotPresentDuration'),
        statusBadge: document.getElementById('statusBadge'),
        statusText: document.getElementById('statusText'),
        videoWrapper: document.querySelector('.video-wrapper')
    };

    // Store previous values for animation triggers
    let prevData = {
        blinkCount: 0,
        yawnCount: 0,
        lostFocusCount: 0
    };

    // Audio Context Setup for Beep
    const audioCtx = new (window.AudioContext || window.webkitAudioContext)();
    let isBeeping = false;

    function playBeep() {
        if (isBeeping || audioCtx.state === 'suspended') return;
        isBeeping = true;
        
        const oscillator = audioCtx.createOscillator();
        const gainNode = audioCtx.createGain();
        
        oscillator.connect(gainNode);
        gainNode.connect(audioCtx.destination);
        
        oscillator.type = 'sine';
        oscillator.frequency.value = 880; // A5
        
        gainNode.gain.setValueAtTime(0, audioCtx.currentTime);
        gainNode.gain.linearRampToValueAtTime(0.3, audioCtx.currentTime + 0.1);
        gainNode.gain.linearRampToValueAtTime(0, audioCtx.currentTime + 0.5);
        
        oscillator.start(audioCtx.currentTime);
        oscillator.stop(audioCtx.currentTime + 0.5);
        
        setTimeout(() => isBeeping = false, 1000); // 1 beep per second max
    }

    // Attempt to resume audio context on first interaction
    document.body.addEventListener('click', () => {
        if (audioCtx.state === 'suspended') {
            audioCtx.resume();
        }
    });

    function highlightChange(element) {
        element.style.color = 'var(--accent-active)';
        element.style.transform = 'scale(1.2)';
        
        setTimeout(() => {
            element.style.color = 'var(--text-main)';
            element.style.transform = 'scale(1)';
            element.style.transition = 'all 0.3s ease';
        }, 300);
    }

    function updateStatus(status) {
        elements.statusText.textContent = status;
        
        // Remove classes
        elements.statusBadge.classList.remove('distracted', 'away');
        elements.videoWrapper.classList.remove('show-overlay');
        
        if (status === 'Distracted' || status === 'Spoof/Sleep') {
            elements.statusBadge.classList.add('distracted');
        } else if (status === 'Away') {
            elements.statusBadge.classList.add('away');
            elements.videoWrapper.classList.add('show-overlay');
        }
    }

    async function fetchMetrics() {
        try {
            const response = await fetch('/metrics');
            if (!response.ok) throw new Error('Network error');
            const data = await response.json();

            // Update numerical values
            elements.blinkCount.textContent = data.blinkCount;
            elements.yawnCount.textContent = data.yawnCount;
            elements.lostFocusCount.textContent = data.lostFocusCount;
            elements.lostFocusDuration.textContent = data.lostFocusDuration;
            elements.faceNotPresentDuration.textContent = data.faceNotPresentDuration;

            // Trigger animations on count increase
            if (data.blinkCount > prevData.blinkCount) highlightChange(elements.blinkCount);
            if (data.yawnCount > prevData.yawnCount) highlightChange(elements.yawnCount);
            if (data.lostFocusCount > prevData.lostFocusCount) highlightChange(elements.lostFocusCount);

            prevData = { ...data };

            // Update status badge
            updateStatus(data.status);

            // Audio Alert Logic check
            if (data.status === 'Away' || data.status === 'Distracted' || data.status === 'Spoof/Sleep') {
                playBeep();
            }

        } catch (error) {
            console.error('Failed to fetch metrics:', error);
            updateStatus('Disconnected');
        }
    }

    // Refresh metrics every 500ms
    setInterval(fetchMetrics, 500);
});
