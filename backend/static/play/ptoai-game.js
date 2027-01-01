(() => {
      const ELEMENTS = [
        {
          id: 'H',
          key: '1',
          atomic: '1',
          symbol: 'H',
          name: 'Legacy Hydrogen',
          subtitle: 'Legacy Predecessor • Superseded In-App',
          block: 's-Block',
          shell: '1s¹ Legacy Anchor',
          registry: 'PRESERVED 1 H CANON',
          promptId: 'LEGACY-CANON-001',
          folder: '/08_ANCHOR',
          accent: '#3B82F6',
          brief10s: 'Element one, Legacy Hydrogen! Our s-Block predecessor. Superseded in-app, yet preserved in locked canon as the foundational validation anchor for the entire matrix.'
        },
        {
          id: 'He',
          key: '2',
          atomic: '2',
          symbol: 'He',
          name: 'Helium',
          subtitle: '1s² Duet Shell • Everyday App Slot',
          block: 's-Block',
          shell: '1s² Duet Shell',
          registry: 'HEL-002 / BASE.ECO-HEL-002',
          promptId: '03.PROMPT-SYS-114',
          folder: '/04_VALIDATION',
          accent: '#22D3EE',
          brief10s: 'Element two, Helium! Built on the one-s-two duet shell, Helium powers your everyday app slot in the s-Block—fast, lightweight, and locked under H-E-L-002.'
        },
        {
          id: 'Mg',
          key: '3',
          atomic: '12',
          symbol: 'Mg',
          name: 'Spark',
          subtitle: 'Alkaline Earth Catalyst • StudioFlows DAG',
          block: 's-Block',
          shell: '[Ne] 3s² Catalyst',
          registry: 'SPK-001 / BASE.SKL-SPK-001',
          promptId: '03.PROMPT-SYS-115',
          folder: '/05_DEPLOY',
          accent: '#3FB950',
          brief10s: 'Element twelve, Spark! Magnesium is our alkaline earth catalyst in the s-Block, igniting deterministic StudioFlows DAG pipelines and automated workflows under locked skill S-P-K-001.'
        },
        {
          id: 'Ne',
          key: '4',
          atomic: '10',
          symbol: 'Ne',
          name: 'Neon',
          subtitle: 'Closed-Shell Architect • Interactive Reasoning',
          block: 'd-Block',
          shell: '[He] 2s²2p⁶ Closed-Shell',
          registry: 'NEO-010 / APEX.ECO-NEO-010',
          promptId: '03.PROMPT-SYS-113',
          folder: '/01_LOGIC',
          accent: '#A371F7',
          brief10s: 'Element ten, Neon! Our d-Block closed-shell architect driving interactive reasoning and complex composition, locked in the master registry as Apex Neo-010.'
        },
        {
          id: 'Ar',
          key: '5',
          atomic: '18',
          symbol: 'Ar',
          name: 'Argon',
          subtitle: 'Outward Blast Shield • Enterprise Defense',
          block: 'd-Block',
          shell: '[Ne] 3s²3p⁶ Blast Shield',
          registry: 'TRIAD-ARGON-018',
          promptId: 'GOV-GUARD-018',
          folder: '/07_GOVERNANCE',
          accent: '#60A5FA',
          brief10s: 'Element eighteen, Argon! Our outward blast shield in the d-Block. Argon enforces enterprise defense, zero-trust boundaries, and strict governance guards across every production deployment.'
        },
        {
          id: 'C',
          key: '6',
          atomic: '6',
          symbol: 'C',
          name: 'Carbon',
          subtitle: 'Long-Horizon Async Audit Engine',
          block: 'd-Block',
          shell: '2s²2p² Audit Lattice',
          registry: 'SHA-256 ZERO-NaN GUARDIAN',
          promptId: 'ASYNC-AUDIT-006',
          folder: '/02_DATA',
          accent: '#D29922',
          brief10s: 'Element six, Carbon! The d-Block long-horizon async audit engine, verifying every SHA-256 commit and zero-NaN guardian check across the Periodic Table of AI.'
        }
      ];

      const PACKETS = [
        { target: 'H', text: 'Preserve the superseded in-app predecessor as the immutable s-Block canon anchor.', clues: ['s-Block', 'Superseded In-App', '/08_ANCHOR'] },
        { target: 'H', text: 'Verify backward-compatibility lock for #10 FT and the foundational 1 H canon.', clues: ['Integrity Lock', 'Legacy Predecessor', 'Preserved Canon'] },
        { target: 'He', text: 'Route a lightweight everyday mobile app chat slot with minimal latency.', clues: ['1s² Duet Shell', 'HEL-002', 's-Block'] },
        { target: 'He', text: 'Dispatch registry prompt 03.PROMPT-SYS-114 for BASE.ECO-HEL-002.', clues: ['Row #75', 'Everyday App', 'Noble-Gas Triad'] },
        { target: 'Mg', text: 'Ignite a multi-step Workspace StudioFlows DAG automation pipeline.', clues: ['Alkaline Earth Catalyst', 'SPK-001', '/05_DEPLOY'] },
        { target: 'Mg', text: 'Execute locked skill BASE.SKL-SPK-001 via 03.PROMPT-SYS-115.', clues: ['Row #76', 'StudioFlows DAG', 's-Block'] },
        { target: 'Ne', text: 'Run deep multi-turn interactive reasoning and primitive composition.', clues: ['[He] 2s²2p⁶', 'Closed-Shell Architect', 'd-Block'] },
        { target: 'Ne', text: 'Commit Apex prompt 03.PROMPT-SYS-113 for APEX.ECO-NEO-010.', clues: ['Row #74', 'NEO-010', '/01_LOGIC'] },
        { target: 'Ar', text: 'Activate the outward blast shield to block an untrusted enterprise payload.', clues: ['[Ne] 3s²3p⁶', 'Enterprise Defense', '/07_GOVERNANCE'] },
        { target: 'Ar', text: 'Enforce Zero-Trust XML boundaries and Tier 1 HITL enterprise guardrails.', clues: ['Enterprise Guard', 'Noble-Gas Triad', 'd-Block'] },
        { target: 'C', text: 'Launch a long-horizon asynchronous audit sweep over overnight commits.', clues: ['Async Audit Engine', 'd-Block', '/02_DATA'] },
        { target: 'C', text: 'Verify SHA-256 hashes and IFERROR Zero-NaN Guardian integrity checks.', clues: ['30,000ms MUTEX', 'Audit Trail', 'Long-Horizon'] }
      ];

      // State
      const state = {
        mode: 'overdrive', // 'overdrive' | 'ledger' | 'explorer'
        running: false,
        soundOn: true,
        voiceOn: true,
        score: 0,
        streak: 0,
        multiplier: 1.0,
        correct: 0,
        attempts: 0,
        lives: 3,
        timeLeft: 60.0,
        packetTime: 10.0,
        packetMaxTime: 10.0,
        currentPacket: null,
        ledgerQueue: [],
        ledgerIndex: 0,
        lockedLedger: { Ne: false, He: false, Mg: false },
        selectedExplorerId: 'H',
        highScore: 0,
        rafId: null,
        lastTs: 0,
        eqInterval: null
      };

      try {
        const saved = localStorage.getItem('ptoai_jb2_highscore');
        if (saved) state.highScore = parseInt(saved, 10) || 0;
      } catch (_) {}

      // DOM refs
      const els = {
        grid: document.getElementById('elementsGrid'),
        statScore: document.getElementById('statScore'),
        statCombo: document.getElementById('statCombo'),
        statTimer: document.getElementById('statTimer'),
        statAcc: document.getElementById('statAcc'),
        statHigh: document.getElementById('statHigh'),
        jb2StatusPill: document.getElementById('jb2StatusPill'),
        jb2Dialogue: document.getElementById('jb2Dialogue'),
        jb2Aura: document.getElementById('jb2Aura'),
        eyeL: document.getElementById('eyeL'),
        eyeR: document.getElementById('eyeR'),
        eqBars: Array.from(document.querySelectorAll('#eqBars .eq-bar')),
        mutexHearts: Array.from(document.querySelectorAll('#mutexHearts .heart-pip')),
        ledgerCount: document.getElementById('ledgerCount'),
        arenaTitle: document.getElementById('arenaTitle'),
        wavePill: document.getElementById('wavePill'),
        packetIdPill: document.getElementById('packetIdPill'),
        packetHintPill: document.getElementById('packetHintPill'),
        dispatchPrompt: document.getElementById('dispatchPrompt'),
        dispatchClues: document.getElementById('dispatchClues'),
        packetBar: document.getElementById('packetBar'),
        feedbackBanner: document.getElementById('feedbackBanner'),
        startBtn: document.getElementById('startBtn'),
        speakBtn: document.getElementById('speakBtn'),
        soundToggle: document.getElementById('soundToggle'),
        voiceToggle: document.getElementById('voiceToggle'),
        tabBtns: Array.from(document.querySelectorAll('.tab-btn')),
        blockBoxes: Array.from(document.querySelectorAll('.block-box')),
        folderNodes: Array.from(document.querySelectorAll('.folder-node'))
      };

      // Web Audio Synth (zero external assets)
      let audioCtx = null;
      function ensureAudio() {
        if (!state.soundOn) return null;
        if (!audioCtx) {
          const Ctx = window.AudioContext || window.webkitAudioContext;
          if (Ctx) audioCtx = new Ctx();
        }
        if (audioCtx && audioCtx.state === 'suspended') audioCtx.resume();
        return audioCtx;
      }

      function playTone(freq, duration = 0.12, type = 'sine', gainVal = 0.08, delay = 0) {
        const ctx = ensureAudio();
        if (!ctx) return;
        const now = ctx.currentTime + delay;
        const osc = ctx.createOscillator();
        const gain = ctx.createGain();
        osc.type = type;
        osc.frequency.setValueAtTime(freq, now);
        gain.gain.setValueAtTime(0.0001, now);
        gain.gain.exponentialRampToValueAtTime(gainVal, now + 0.015);
        gain.gain.exponentialRampToValueAtTime(0.0001, now + duration);
        osc.connect(gain);
        gain.connect(ctx.destination);
        osc.start(now);
        osc.stop(now + duration + 0.02);
      }

      function sfxCorrect(streak) {
        const base = 440 + Math.min(streak, 8) * 45;
        playTone(base, 0.11, 'triangle', 0.09, 0);
        playTone(base * 1.25, 0.14, 'triangle', 0.09, 0.07);
        if (streak >= 4) playTone(base * 1.5, 0.18, 'sine', 0.08, 0.14);
      }

      function sfxWrong() {
        playTone(190, 0.16, 'sawtooth', 0.07, 0);
        playTone(135, 0.22, 'sawtooth', 0.07, 0.09);
      }

      function sfxFanfare() {
        [523.25, 659.25, 783.99, 1046.5].forEach((f, idx) => {
          playTone(f, 0.22, 'triangle', 0.09, idx * 0.09);
        });
      }

      function pulseEq(activeMs = 900) {
        if (state.eqInterval) clearInterval(state.eqInterval);
        const endAt = performance.now() + activeMs;
        state.eqInterval = setInterval(() => {
          const remaining = endAt - performance.now();
          if (remaining <= 0) {
            clearInterval(state.eqInterval);
            state.eqInterval = null;
            els.eqBars.forEach(b => (b.style.height = '4px'));
            return;
          }
          els.eqBars.forEach(b => {
            const h = 4 + Math.floor(Math.random() * 18);
            b.style.height = h + 'px';
          });
        }, 90);
      }

      function speakLine(text) {
        els.jb2Dialogue.textContent = text;
        pulseEq(Math.min(5000, Math.max(900, text.length * 42)));
        if (!state.voiceOn || !('speechSynthesis' in window)) return;
        try {
          window.speechSynthesis.cancel();
          const u = new SpeechSynthesisUtterance(text);
          u.rate = 1.08;
          u.pitch = 1.05;
          window.speechSynthesis.speak(u);
        } catch (_) {}
      }

      function setJuiceBotMood(mood) {
        const colors = {
          idle: '#22D3EE',
          happy: '#3FB950',
          alert: '#F85149',
          gold: '#E3B341',
          purple: '#A371F7'
        };
        const c = colors[mood] || colors.idle;
        els.eyeL.setAttribute('fill', c);
        els.eyeR.setAttribute('fill', c);
        els.jb2Aura.setAttribute('stroke', c);
      }

      // Render 6 Element Cards
      function renderElementCards() {
        els.grid.innerHTML = '';
        ELEMENTS.forEach(el => {
          const btn = document.createElement('button');
          btn.type = 'button';
          btn.className = 'element-card';
          btn.dataset.id = el.id;
          btn.style.setProperty('--el-accent', el.accent);
          btn.innerHTML = `
            <div class="el-head">
              <div class="el-tile">
                <span class="el-num">${el.atomic}</span>
                <span class="el-sym">${el.symbol}</span>
              </div>
              <span class="key-badge">KEY ${el.key}</span>
            </div>
            <div class="el-name">${el.name}</div>
            <div class="el-role">${el.subtitle}</div>
            <div class="el-footer">
              <span>${el.block}</span>
              <span>${el.folder}</span>
            </div>
          `;
          btn.addEventListener('click', () => handleElementClick(el.id));
          els.grid.appendChild(btn);
        });
      }

      function highlightBus(el) {
        els.blockBoxes.forEach(b => b.classList.toggle('lit', b.dataset.block === el.block));
        els.folderNodes.forEach(f => f.classList.toggle('active', f.dataset.folder === el.folder));
      }

      function updateTelemetry() {
        els.statScore.textContent = state.score.toLocaleString();
        els.statCombo.textContent = state.multiplier.toFixed(2) + 'x';
        const acc = state.attempts === 0 ? 100 : Math.round((state.correct / state.attempts) * 100);
        els.statAcc.textContent = acc + '%';
        els.statHigh.textContent = state.highScore.toLocaleString();

        if (state.mode === 'overdrive') {
          els.statTimer.textContent = Math.max(0, state.timeLeft).toFixed(1) + 's';
          els.statTimer.className = 'stat-value ' + (state.timeLeft <= 10 ? 'danger' : 'gold');
          const waveNum = Math.min(6, Math.floor((60 - Math.max(0.01, state.timeLeft)) / 10) + 1);
          els.wavePill.textContent = state.running ? `WAVE ${waveNum} / 6 (10s SECTOR)` : 'READY // 6 × 10s WAVES';
        } else if (state.mode === 'ledger') {
          els.statTimer.textContent = `${state.ledgerIndex} / ${PACKETS.length}`;
          els.statTimer.className = 'stat-value purple';
          els.wavePill.textContent = state.running ? 'LEDGER VERIFICATION ACTIVE' : '12 CANONICAL COMMITS';
        } else {
          els.statTimer.textContent = '10s BRIEF';
          els.statTimer.className = 'stat-value blue';
          els.wavePill.textContent = 'STUDY & AUDIO DECK';
        }

        els.mutexHearts.forEach((pip, idx) => {
          pip.classList.toggle('lost', idx >= state.lives);
        });

        const lockedCount = Object.values(state.lockedLedger).filter(Boolean).length;
        els.ledgerCount.textContent = `${lockedCount} / 3 LOCKED`;
        ['Ne', 'He', 'Mg'].forEach(sym => {
          const badge = document.getElementById('badge-' + sym);
          const row = badge.closest('.ledger-row');
          if (state.lockedLedger[sym]) {
            badge.textContent = 'LOCKED';
            badge.className = 'pill verified';
            row.classList.add('locked');
          } else {
            badge.textContent = 'PENDING';
            badge.className = 'pill';
            row.classList.remove('locked');
          }
        });
      }

      function saveHighScore() {
        if (state.score > state.highScore) {
          state.highScore = state.score;
          try {
            localStorage.setItem('ptoai_jb2_highscore', String(state.highScore));
          } catch (_) {}
        }
      }

      function nextPacket() {
        if (state.mode === 'ledger') {
          if (state.ledgerIndex >= state.ledgerQueue.length) {
            finishGame(true);
            return;
          }
          state.currentPacket = state.ledgerQueue[state.ledgerIndex];
          els.packetIdPill.textContent = `COMMIT #${state.ledgerIndex + 1} OF ${state.ledgerQueue.length}`;
        } else {
          let candidate;
          do {
            candidate = PACKETS[Math.floor(Math.random() * PACKETS.length)];
          } while (state.currentPacket && candidate.text === state.currentPacket.text);
          state.currentPacket = candidate;
          state.packetMaxTime = Math.max(5.5, 10.0 - Math.floor((60 - state.timeLeft) / 10) * 0.7);
          state.packetTime = state.packetMaxTime;
          els.packetIdPill.textContent = `PACKET #${String(state.attempts + 1).padStart(2, '0')}`;
        }

        els.dispatchPrompt.textContent = state.currentPacket.text;
        els.dispatchClues.innerHTML = state.currentPacket.clues
          .map(c => `<span class="clue-chip">${c}</span>`)
          .join('');
        els.packetBar.style.width = '100%';
        els.packetBar.className = 'progress-fill';
      }

      function flashCard(id, cls) {
        const card = els.grid.querySelector(`.element-card[data-id="${id}"]`);
        if (!card) return;
        card.classList.remove('flash-correct', 'flash-wrong');
        void card.offsetWidth;
        card.classList.add(cls);
        setTimeout(() => card.classList.remove(cls), 360);
      }

      function handleElementClick(id) {
        const el = ELEMENTS.find(e => e.id === id);
        if (!el) return;

        if (state.mode === 'explorer') {
          showExplorerElement(el, true);
          return;
        }

        if (!state.running || !state.currentPacket) {
          startMission();
          return;
        }

        state.attempts += 1;
        const isCorrect = el.id === state.currentPacket.target;

        if (isCorrect) {
          state.correct += 1;
          state.streak += 1;
          state.multiplier = Math.min(5.0, +(1.0 + state.streak * 0.5).toFixed(2));
          const speedBonus = state.mode === 'overdrive' ? Math.round((state.packetTime / state.packetMaxTime) * 50) : 40;
          const pts = Math.round((100 + speedBonus) * state.multiplier);
          state.score += pts;
          saveHighScore();

          if (el.id === 'Ne' || el.id === 'He' || el.id === 'Mg') {
            state.lockedLedger[el.id] = true;
          }

          flashCard(id, 'flash-correct');
          highlightBus(el);
          sfxCorrect(state.streak);
          setJuiceBotMood(state.multiplier >= 4.5 ? 'gold' : 'happy');

          els.feedbackBanner.className = 'feedback-banner ok';
          els.feedbackBanner.textContent = `VERIFIED // Routed to ${el.atomic} ${el.symbol} (${el.name}) → ${el.folder} (+${pts} pts, ${state.multiplier.toFixed(2)}x)`;

          if (state.multiplier === 4.5) {
            speakLine(`4.50x Synergy unlocked! HH050 to HH126 Milestone Gate reached!`);
          } else {
            els.jb2Dialogue.textContent = `${el.name} locked! ${el.brief10s}`;
            pulseEq(700);
          }

          if (state.mode === 'ledger') {
            state.ledgerIndex += 1;
          }
          nextPacket();
        } else {
          const rightEl = ELEMENTS.find(e => e.id === state.currentPacket.target);
          state.streak = 0;
          state.multiplier = 1.0;
          state.lives = Math.max(0, state.lives - 1);

          flashCard(id, 'flash-wrong');
          sfxWrong();
          setJuiceBotMood('alert');

          els.feedbackBanner.className = 'feedback-banner err';
          els.feedbackBanner.textContent = `ROUTING MISMATCH // Expected ${rightEl.atomic} ${rightEl.symbol} (${rightEl.name} • ${rightEl.block}). Mutex lock lost.`;
          els.jb2Dialogue.textContent = `Hold up—that workload belongs to ${rightEl.name} (${rightEl.atomic} ${rightEl.symbol}) in the ${rightEl.block}!`;
          pulseEq(700);

          if (state.lives <= 0) {
            finishGame(false);
            return;
          }
          if (state.mode === 'ledger') {
            state.ledgerIndex += 1;
          }
          nextPacket();
        }
        updateTelemetry();
      }

      function tick(ts) {
        if (!state.running || state.mode !== 'overdrive') return;
        if (!state.lastTs) state.lastTs = ts;
        const dt = Math.min(0.1, (ts - state.lastTs) / 1000);
        state.lastTs = ts;

        state.timeLeft -= dt;
        state.packetTime -= dt;

        if (state.packetTime <= 0) {
          state.attempts += 1;
          state.streak = 0;
          state.multiplier = 1.0;
          state.lives = Math.max(0, state.lives - 1);
          sfxWrong();
          setJuiceBotMood('alert');
          els.feedbackBanner.className = 'feedback-banner err';
          els.feedbackBanner.textContent = 'PACKET TIMEOUT // 10-second window expired before deterministic routing.';
          if (state.lives <= 0) {
            finishGame(false);
            return;
          }
          nextPacket();
        }

        const pct = Math.max(0, (state.packetTime / state.packetMaxTime) * 100);
        els.packetBar.style.width = pct + '%';
        els.packetBar.className = 'progress-fill' + (pct < 25 ? ' crit' : pct < 50 ? ' warn' : '');

        if (state.timeLeft <= 0) {
          state.timeLeft = 0;
          finishGame(true);
          return;
        }

        updateTelemetry();
        state.rafId = requestAnimationFrame(tick);
      }

      function startMission() {
        if (state.rafId) cancelAnimationFrame(state.rafId);
        state.running = true;
        state.score = 0;
        state.streak = 0;
        state.multiplier = 1.0;
        state.correct = 0;
        state.attempts = 0;
        state.lives = 3;
        state.timeLeft = 60.0;
        state.lockedLedger = { Ne: false, He: false, Mg: false };
        state.lastTs = 0;

        if (state.mode === 'ledger') {
          state.ledgerQueue = [...PACKETS].sort(() => Math.random() - 0.5);
          state.ledgerIndex = 0;
        }

        els.jb2StatusPill.textContent = 'ACTIVE';
        els.startBtn.textContent = 'Restart Mission';
        els.feedbackBanner.className = 'feedback-banner';
        els.feedbackBanner.textContent = 'Deterministic bus live. Press keys 1–6 or click an element card to route!';
        setJuiceBotMood('idle');
        speakLine(
          state.mode === 'overdrive'
            ? '60-second Overdrive engaged! Route every AI workload to its canonical element before the timer drains.'
            : 'Commit Ledger verification engaged! Match all 12 canonical dispatches to lock the registry.'
        );

        nextPacket();
        updateTelemetry();
        if (state.mode === 'overdrive') {
          state.rafId = requestAnimationFrame(tick);
        }
      }

      function finishGame(completed) {
        state.running = false;
        if (state.rafId) cancelAnimationFrame(state.rafId);
        saveHighScore();

        const acc = state.attempts === 0 ? 0 : Math.round((state.correct / state.attempts) * 100);
        const rank =
          completed && acc >= 90 && state.score >= 2500
            ? 'VERIFIED_LOCKED_CANON [APEX]'
            : completed && acc >= 75
              ? 'VERIFIED_LOCKED_CANON'
              : 'NEEDS RE-CALIBRATION';

        els.jb2StatusPill.textContent = completed ? 'COMPLETE' : 'LOCKOUT';
        els.packetIdPill.textContent = rank;
        els.dispatchPrompt.textContent = completed
          ? `Mission Complete! Final Score: ${state.score.toLocaleString()} (${state.correct}/${state.attempts} routed, ${acc}% accuracy).`
          : `Mutex Integrity Depleted! Final Score: ${state.score.toLocaleString()} (${state.correct}/${state.attempts} routed).`;
        els.dispatchClues.innerHTML = `
          <span class="clue-chip">Rank: ${rank}</span>
          <span class="clue-chip">High Score: ${state.highScore.toLocaleString()}</span>
          <span class="clue-chip">Status: ${completed ? 'DETERMINISTIC' : 'RETRY READY'}</span>
        `;
        els.packetBar.style.width = completed ? '100%' : '0%';
        els.packetBar.className = 'progress-fill' + (completed ? '' : ' crit');
        els.feedbackBanner.className = 'feedback-banner ' + (completed ? 'ok' : 'err');
        els.feedbackBanner.textContent = completed
          ? 'All routes audited under SHA-256 Zero-NaN Guardian. Play again or switch modes!'
          : 'Review the 10s Element Deck to master all 6 elements, then run Overdrive again!';
        els.startBtn.textContent = 'Play Again';

        if (completed) {
          sfxFanfare();
          setJuiceBotMood('gold');
          speakLine(`Mission complete! You scored ${state.score} points with ${acc} percent accuracy. Status: ${rank}.`);
        } else {
          sfxWrong();
          setJuiceBotMood('alert');
          speakLine(`Mutex lockout! You scored ${state.score} points. Check the 10-second Element Deck and jump right back in.`);
        }
        updateTelemetry();
      }

      function showExplorerElement(el, speak = false) {
        state.selectedExplorerId = el.id;
        els.grid.querySelectorAll('.element-card').forEach(c => {
          c.classList.toggle('selected', c.dataset.id === el.id);
        });
        highlightBus(el);
        setJuiceBotMood('purple');
        els.packetIdPill.textContent = `ELEMENT ${el.atomic} ${el.symbol} // 10s BRIEF`;
        els.packetHintPill.textContent = `${el.block} • ${el.folder}`;
        els.dispatchPrompt.textContent = `${el.atomic} ${el.symbol} — ${el.name}: ${el.brief10s}`;
        els.dispatchClues.innerHTML = `
          <div class="explorer-detail" style="width:100%;">
            <div class="detail-kv"><div class="detail-k">Electron / Role</div><div class="detail-v">${el.shell}</div></div>
            <div class="detail-kv"><div class="detail-k">Registry Code</div><div class="detail-v">${el.registry}</div></div>
            <div class="detail-kv"><div class="detail-k">Prompt ID</div><div class="detail-v">${el.promptId}</div></div>
            <div class="detail-kv"><div class="detail-k">Repository Bus</div><div class="detail-v">${el.folder}</div></div>
          </div>
        `;
        els.packetBar.style.width = '100%';
        els.packetBar.className = 'progress-fill';
        els.feedbackBanner.className = 'feedback-banner ok';
        els.feedbackBanner.textContent = `CANONICAL SPEC // Click any element (or press 1–6) to inspect and hear JuiceBot2's 10-second brief.`;

        if (speak) {
          playTone(520, 0.1, 'triangle', 0.07, 0);
          speakLine(el.brief10s);
        }
      }

      function switchMode(newMode) {
        if (state.rafId) cancelAnimationFrame(state.rafId);
        state.running = false;
        state.mode = newMode;

        els.tabBtns.forEach(b => {
          const active = b.dataset.mode === newMode;
          b.classList.toggle('active', active);
          b.setAttribute('aria-selected', String(active));
        });

        els.grid.querySelectorAll('.element-card').forEach(c => c.classList.remove('selected'));

        if (newMode === 'overdrive') {
          els.arenaTitle.textContent = '60-Second Overdrive — Live Packet Dispatch';
          els.startBtn.style.display = 'inline-flex';
          els.startBtn.textContent = 'Start 60s Overdrive';
          els.speakBtn.style.display = 'none';
          els.packetIdPill.textContent = 'PACKET #00';
          els.packetHintPill.textContent = 'KEYS 1–6 OR CLICK ELEMENT';
          els.dispatchPrompt.textContent = 'Route incoming AI runtime workloads to the exact canonical element across six 10-second waves.';
          els.dispatchClues.innerHTML = `
            <span class="clue-chip">60s Sprint = 6 × 10s Waves</span>
            <span class="clue-chip">4.50x Synergy = Milestone Gate</span>
            <span class="clue-chip">3 Mutex Integrity Locks</span>
          `;
          els.feedbackBanner.className = 'feedback-banner';
          els.feedbackBanner.textContent = 'Press Start 60s Overdrive when ready.';
        } else if (newMode === 'ledger') {
          els.arenaTitle.textContent = 'Commit Ledger Mastery — 12 Canonical Dispatches';
          els.startBtn.style.display = 'inline-flex';
          els.startBtn.textContent = 'Start Ledger Audit';
          els.speakBtn.style.display = 'none';
          els.packetIdPill.textContent = 'COMMIT #0 OF 12';
          els.packetHintPill.textContent = 'UNTIMED PRECISION MODE';
          els.dispatchPrompt.textContent = 'Verify all 12 canonical prompts, shells, and governance rules without losing your 3 Mutex locks.';
          els.dispatchClues.innerHTML = `
            <span class="clue-chip">#74 NEO-010</span>
            <span class="clue-chip">#75 HEL-002</span>
            <span class="clue-chip">#76 SPK-001</span>
          `;
          els.feedbackBanner.className = 'feedback-banner';
          els.feedbackBanner.textContent = 'Press Start Ledger Audit to verify all 12 canonical commits.';
        } else {
          els.arenaTitle.textContent = '10-Second Element Deck — Interactive Study Mode';
          els.startBtn.style.display = 'none';
          els.speakBtn.style.display = 'inline-flex';
          const el = ELEMENTS.find(e => e.id === state.selectedExplorerId) || ELEMENTS[0];
          showExplorerElement(el, false);
        }
        updateTelemetry();
      }

      // Wire Controls
      els.tabBtns.forEach(btn => btn.addEventListener('click', () => switchMode(btn.dataset.mode)));
      els.startBtn.addEventListener('click', startMission);
      els.speakBtn.addEventListener('click', () => {
        const el = ELEMENTS.find(e => e.id === state.selectedExplorerId) || ELEMENTS[0];
        speakLine(el.brief10s);
      });

      els.soundToggle.addEventListener('click', () => {
        state.soundOn = !state.soundOn;
        els.soundToggle.textContent = state.soundOn ? 'SFX: ON' : 'SFX: OFF';
        els.soundToggle.setAttribute('aria-pressed', String(state.soundOn));
      });

      els.voiceToggle.addEventListener('click', () => {
        state.voiceOn = !state.voiceOn;
        els.voiceToggle.textContent = state.voiceOn ? 'VOICE: ON' : 'VOICE: OFF';
        els.voiceToggle.setAttribute('aria-pressed', String(state.voiceOn));
        if (!state.voiceOn && 'speechSynthesis' in window) {
          try { window.speechSynthesis.cancel(); } catch (_) {}
        }
      });

      window.addEventListener('keydown', e => {
        if (e.target && (e.target.tagName === 'INPUT' || e.target.tagName === 'TEXTAREA')) return;
        const idx = parseInt(e.key, 10);
        if (idx >= 1 && idx <= 6) {
          e.preventDefault();
          handleElementClick(ELEMENTS[idx - 1].id);
        } else if (e.key === 'Enter' && !state.running && state.mode !== 'explorer') {
          startMission();
        }
      });

      // Init
      renderElementCards();
      updateTelemetry();
    })();