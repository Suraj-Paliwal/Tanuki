# UI-UX-001 — design documentation, 2026-12-05

Target: ui/ux.md. User requested voice interaction recording, camera considerations and web layout documentation. No implementation, device capture or participant approval claimed. Existing unrelated avatar edits were left untouched.

Fresh read-only reviewer Halley (01a2453b-aa79-77a0-89a2-07bc9bb8f28b; fork_context=false) returned NEEDS_FIXES on snapshot SHA-256 31B8C570FBEC667518A76615A1E3D9EE5D2D0AC22E3BF0EF76DD2DCE42E6DA7C. Coordinator summary of original report retained in conversation:

- UX-R01-F1 Major: researcher Stop could leave session capture running. Added an explicit transition table for completion, cap and both Stop sources during recall/ratings/inter-trial periods. Either Stop closes all capture, including preview; no automatic restart.
- UX-R01-F2 Minor: preview-only transmission conflict. Preview-only is strictly local, not transmitted/stored; remote thumbnail only in authorized saved-video mode.
- UX-R01-F3 Minor: ambiguous start-audio label. Changed to 録音を開始する / Start recording.

Fresh read-only fix reviewer Darwin (01a2453c-b8a7-7862-9334-b9dc71cb6b3a; fork_context=false) verified all three fixes and reported no remaining defects within that scope. Final SHA-256: 4A494B66D72973C54468154E2B2C4B0C931C3F5F3B8D5DB51299BE06C8E5E582. Only documentation inspected; no device/browser tests or collection occurred. Review is not implementation acceptance, ethics approval, or proof of audio/video synchronization.

Next: review the design and recording-period/data-inventory proposals, then implement and test in bounded checkpoints. Video purpose, consent, retention and modality-failure policy remain research-owned decisions.
