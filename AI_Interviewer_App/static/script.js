document.addEventListener('DOMContentLoaded', () => {
    // --- DOM Element References ---
    const setupPanel = document.getElementById('setupPanel');
    const interviewWorkspace = document.getElementById('interviewWorkspace');
    
    const candidateNameInput = document.getElementById('candidateName');
    const domainSelect = document.getElementById('domainSelect');
    const resumeFileInput = document.getElementById('resumeFile');
    const fileNameDisplay = document.getElementById('fileNameDisplay');
    const apiKeyInput = document.getElementById('apiKeyInput');
    const toggleApiKeyBtn = document.getElementById('toggleApiKeyBtn');
    const startButton = document.getElementById('startButton');

    const userVideo = document.getElementById('userVideo');
    const aiVisual = document.getElementById('aiVisual');
    const avatarPulse = document.getElementById('avatarPulse');
    const aiStatusBadge = document.getElementById('aiStatusBadge');
    const activeDomainTag = document.getElementById('activeDomainTag');
    const qCountBadge = document.getElementById('qCountBadge');
    
    const chatLog = document.getElementById('chatLog');
    const interviewerAudio = document.getElementById('interviewerAudio');
    const statusDot = document.getElementById('statusDot');
    const statusText = document.getElementById('statusText');
    
    const recordButton = document.getElementById('recordButton');
    const evaluateButton = document.getElementById('evaluateButton');
    const resetButton = document.getElementById('resetButton');

    // Evaluation Modal Elements
    const evalModal = document.getElementById('evalModal');
    const closeModalBtn = document.getElementById('closeModalBtn');
    const evalOverallScore = document.getElementById('evalOverallScore');
    const valTech = document.getElementById('valTech');
    const barTech = document.getElementById('barTech');
    const valComm = document.getElementById('valComm');
    const barComm = document.getElementById('barComm');
    const valProb = document.getElementById('valProb');
    const barProb = document.getElementById('barProb');
    const strengthsList = document.getElementById('strengthsList');
    const improvementsList = document.getElementById('improvementsList');
    const domainSuitabilityText = document.getElementById('domainSuitabilityText');
    const upskillingList = document.getElementById('upskillingList');
    const downloadPdfBtn = document.getElementById('downloadPdfBtn');

    // Audio Visualizer Canvas
    const audioWaveCanvas = document.getElementById('audioWaveCanvas');
    const canvasCtx = audioWaveCanvas ? audioWaveCanvas.getContext('2d') : null;

    // --- State Variables ---
    let conversationHistory = "";
    let resumeSummary = "";
    let candidateName = "";
    let selectedDomain = "";
    let apiKey = "";
    let questionCount = 0;
    
    let mediaRecorder = null;
    let audioChunks = [];
    let isRecording = false;
    let animFrameId = null;

    // --- UI Helper Functions ---
    function setStatus(text, type = "green") {
        if (statusText) statusText.textContent = text;
        if (statusDot) {
            statusDot.className = `status-dot ${type}`;
        }
    }

    function addMessageToLog(text, sender) {
        const bubble = document.createElement('div');
        bubble.className = `chat-bubble ${sender}`;
        
        const senderLabel = document.createElement('div');
        senderLabel.className = 'chat-sender';
        senderLabel.textContent = sender === 'ai' ? 'AI Interviewer' : (candidateName || 'Candidate');
        
        const contentDiv = document.createElement('div');
        contentDiv.innerHTML = text.replace(/\*\*(.*?)\*\*/g, '<strong>$1</strong>');

        bubble.appendChild(senderLabel);
        bubble.appendChild(contentDiv);
        chatLog.appendChild(bubble);
        chatLog.scrollTop = chatLog.scrollHeight;
    }

    function drawAudioWave(active = false) {
        if (!canvasCtx) return;
        const width = audioWaveCanvas.width;
        const height = audioWaveCanvas.height;
        
        canvasCtx.clearRect(0, 0, width, height);
        canvasCtx.beginPath();
        canvasCtx.lineWidth = 2;
        canvasCtx.strokeStyle = active ? '#6366f1' : '#334155';

        const time = Date.now() * 0.005;
        for (let x = 0; x < width; x++) {
            const y = height / 2 + (active ? Math.sin(x * 0.05 + time) * 12 : Math.sin(x * 0.02 + time) * 2);
            if (x === 0) canvasCtx.moveTo(x, y);
            else canvasCtx.lineTo(x, y);
        }
        canvasCtx.stroke();

        if (active) {
            animFrameId = requestAnimationFrame(() => drawAudioWave(true));
        }
    }

    function playAiAudio(audioUrl, textFallback = "") {
        if (avatarPulse) avatarPulse.classList.add('active');
        if (aiStatusBadge) {
            aiStatusBadge.textContent = 'SPEAKING';
            aiStatusBadge.className = 'badge speaking-badge';
        }
        drawAudioWave(true);

        const stopSpeakingUI = () => {
            if (avatarPulse) avatarPulse.classList.remove('active');
            if (aiStatusBadge) {
                aiStatusBadge.textContent = 'LISTENING';
                aiStatusBadge.className = 'badge idle-badge';
            }
            if (animFrameId) cancelAnimationFrame(animFrameId);
            drawAudioWave(false);
            setStatus("AI finished speaking. Click 'Record Spoken Answer' to reply.", "green");
        };

        if (audioUrl) {
            interviewerAudio.src = audioUrl;
            interviewerAudio.play().catch(e => {
                console.warn("Audio element play error:", e);
                stopSpeakingUI();
            });
            interviewerAudio.onended = stopSpeakingUI;
        } else if ('speechSynthesis' in window && textFallback) {
            const utterance = new SpeechSynthesisUtterance(textFallback.replace(/[\*\#\_]/g, ''));
            utterance.rate = 1.0;
            utterance.onend = stopSpeakingUI;
            utterance.onerror = stopSpeakingUI;
            window.speechSynthesis.speak(utterance);
        } else {
            setTimeout(stopSpeakingUI, 2000);
        }
    }


    async function setupWebcam() {
        try {
            const stream = await navigator.mediaDevices.getUserMedia({ video: true, audio: true });
            userVideo.srcObject = stream;
            
            const audioTracks = stream.getAudioTracks();
            if (audioTracks.length > 0) {
                let options = {};
                if (typeof MediaRecorder.isTypeSupported === 'function') {
                    if (MediaRecorder.isTypeSupported('audio/webm;codecs=opus')) {
                        options = { mimeType: 'audio/webm;codecs=opus' };
                    } else if (MediaRecorder.isTypeSupported('audio/webm')) {
                        options = { mimeType: 'audio/webm' };
                    }
                }
                mediaRecorder = new MediaRecorder(new MediaStream(audioTracks), options);
                mediaRecorder.ondataavailable = event => event.data && event.data.size > 0 && audioChunks.push(event.data);
                mediaRecorder.onstop = handleRecordingStop;
            }
        } catch (err) {
            console.warn("Webcam/Mic permission warning:", err);
            setStatus("Microphone/Camera access restricted. Standard text mode available.", "red");
        }
    }

    // --- File Upload UI Handler ---
    if (resumeFileInput && fileNameDisplay) {
        resumeFileInput.addEventListener('change', () => {
            if (resumeFileInput.files.length > 0) {
                fileNameDisplay.textContent = `Attached: ${resumeFileInput.files[0].name}`;
                fileNameDisplay.style.color = '#818cf8';
            }
        });
    }

    if (toggleApiKeyBtn && apiKeyInput) {
        toggleApiKeyBtn.addEventListener('click', () => {
            const currentType = apiKeyInput.getAttribute('type');
            apiKeyInput.setAttribute('type', currentType === 'password' ? 'text' : 'password');
        });
    }

    // --- Event Listener: Start Interview ---
    startButton.addEventListener('click', async () => {
        candidateName = candidateNameInput.value.trim() || "Candidate Learner";
        selectedDomain = domainSelect.value;
        apiKey = apiKeyInput.value.trim();

        startButton.disabled = true;
        startButton.innerHTML = `<i class="fa-solid fa-spinner fa-spin"></i> Parsing Resume & Initializing Gemini...`;

        const formData = new FormData();
        formData.append('candidate_name', candidateName);
        formData.append('domain', selectedDomain);
        formData.append('api_key', apiKey);
        if (resumeFileInput.files.length > 0) {
            formData.append('resume', resumeFileInput.files[0]);
        }

        try {
            const response = await fetch('/start-interview', {
                method: 'POST',
                body: formData
            });

            if (!response.ok) throw new Error('Server error starting session');
            const data = await response.json();

            conversationHistory = data.conversation;
            resumeSummary = data.resume_summary;
            questionCount = 1;

            // Transition UI
            setupPanel.style.display = 'none';
            interviewWorkspace.style.display = 'block';
            activeDomainTag.textContent = `Domain: ${selectedDomain} | Candidate: ${candidateName}`;
            qCountBadge.textContent = `Question ${questionCount}`;
            
            chatLog.innerHTML = '';
            addMessageToLog(data.question, 'ai');
            playAiAudio(data.audio_url, data.question);

            setStatus('Interview session initiated. Speak into microphone when ready.', 'green');
        } catch (error) {
            console.error("Start interview error:", error);
            alert(`Error starting interview: ${error.message}`);
            startButton.disabled = false;
            startButton.innerHTML = `<i class="fa-solid fa-play"></i> Start AI Interview Session`;
        }
    });

    // --- Voice Recording Flow ---
    recordButton.addEventListener('click', () => {
        if (!mediaRecorder) {
            alert("Microphone stream not initialized. Please grant microphone permissions.");
            return;
        }

        if (isRecording) {
            // Stop Recording
            try { mediaRecorder.stop(); } catch (e) {}
            recordButton.innerHTML = `<i class="fa-solid fa-microphone"></i> Record Spoken Answer`;
            recordButton.classList.remove('recording');
            isRecording = false;
            setStatus("Transcribing spoken response with Whisper ASR...", "blue");
        } else {
            // Start Recording
            audioChunks = [];
            try {
                mediaRecorder.start(100);
                recordButton.innerHTML = `<i class="fa-solid fa-square"></i> Stop Recording Answer`;
                recordButton.classList.add('recording');
                isRecording = true;
                setStatus("Recording answer... Speak clearly into microphone.", "red");
            } catch (e) {
                console.error("Mic record start error:", e);
            }
        }
    });

    async function handleRecordingStop() {
        if (audioChunks.length === 0) {
            setStatus("No audio recorded. Please try recording again.", "red");
            return;
        }

        const mimeType = (mediaRecorder && mediaRecorder.mimeType) || 'audio/webm';
        const audioBlob = new Blob(audioChunks, { type: mimeType });
        audioChunks = [];

        const formData = new FormData();
        formData.append('audio', audioBlob, 'candidate_speech.webm');
        formData.append('conversation_history', conversationHistory);
        formData.append('domain', selectedDomain);
        formData.append('resume_summary', resumeSummary);
        formData.append('api_key', apiKey);

        try {
            recordButton.disabled = true;
            const response = await fetch('/process-response', {
                method: 'POST',
                body: formData
            });

            if (!response.ok) throw new Error("Audio transcription server error");
            const data = await response.json();

            conversationHistory = data.conversation;
            questionCount += 1;
            qCountBadge.textContent = `Question ${questionCount}`;

            addMessageToLog(data.transcription, 'user');
            addMessageToLog(data.ai_response, 'ai');
            playAiAudio(data.audio_url, data.ai_response);

        } catch (err) {
            console.error("Audio process error:", err);
            setStatus(`Audio processing error: ${err.message}`, "red");
        } finally {
            recordButton.disabled = false;
        }
    }

    // --- Performance Evaluation Modal Flow ---
    evaluateButton.addEventListener('click', async () => {
        evaluateButton.disabled = true;
        evaluateButton.innerHTML = `<i class="fa-solid fa-spinner fa-spin"></i> Generating Gemini Evaluation...`;

        try {
            const response = await fetch('/evaluate-interview', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({
                    candidate_name: candidateName,
                    domain: selectedDomain,
                    resume_summary: resumeSummary,
                    conversation_history: conversationHistory,
                    api_key: apiKey
                })
            });

            if (!response.ok) throw new Error("Evaluation error");
            const resData = await response.json();
            const evalObj = resData.evaluation;

            // Populate Modal Fields
            evalOverallScore.textContent = evalObj.overall_score || 85;
            
            valTech.textContent = `${evalObj.technical_depth || 80}%`;
            barTech.style.width = `${evalObj.technical_depth || 80}%`;

            valComm.textContent = `${evalObj.communication_rating || 85}%`;
            barComm.style.width = `${evalObj.communication_rating || 85}%`;

            valProb.textContent = `${evalObj.problem_solving_rating || 82}%`;
            barProb.style.width = `${evalObj.problem_solving_rating || 82}%`;

            // Lists
            strengthsList.innerHTML = (evalObj.strengths || []).map(s => `<li>${s}</li>`).join('');
            improvementsList.innerHTML = (evalObj.improvement_areas || []).map(i => `<li>${i}</li>`).join('');
            domainSuitabilityText.textContent = evalObj.domain_suitability || "High suitability for target domain.";
            upskillingList.innerHTML = (evalObj.upskilling_recommendations || []).map(u => `<li>${u}</li>`).join('');

            if (evalObj.pdf_url) {
                downloadPdfBtn.href = evalObj.pdf_url;
            }

            evalModal.style.display = 'flex';
        } catch (err) {
            console.error("Evaluation trigger error:", err);
            alert(`Evaluation error: ${err.message}`);
        } finally {
            evaluateButton.disabled = false;
            evaluateButton.innerHTML = `<i class="fa-solid fa-chart-pie"></i> End & Evaluate Performance`;
        }
    });

    closeModalBtn.addEventListener('click', () => {
        evalModal.style.display = 'none';
    });

    resetButton.addEventListener('click', () => {
        if (isRecording && mediaRecorder) {
            try { mediaRecorder.stop(); } catch(e){}
            isRecording = false;
        }
        interviewerAudio.pause();
        conversationHistory = "";
        questionCount = 0;
        
        interviewWorkspace.style.display = 'none';
        setupPanel.style.display = 'block';
        startButton.disabled = false;
        startButton.innerHTML = `<i class="fa-solid fa-play"></i> Start AI Interview Session`;
    });

    // Initialize media
    setupWebcam();
    drawAudioWave(false);
});

