from oc_collector.consent import ConsentGate


def test_consent_workflow(tmp_path):
    consent_file = tmp_path / "consent.json"
    gate = ConsentGate(consent_file)

    # Initial state
    assert not gate.is_consented()
    assert not gate.is_paused()
    assert not gate.is_capture_allowed()

    # Accept consent
    gate.accept()
    assert gate.is_consented()
    assert not gate.is_paused()
    assert gate.is_capture_allowed()

    # Pause capture
    gate.pause()
    assert gate.is_consented()
    assert gate.is_paused()
    assert not gate.is_capture_allowed()

    # Resume capture
    gate.resume()
    assert gate.is_consented()
    assert not gate.is_paused()
    assert gate.is_capture_allowed()
