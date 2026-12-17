from ultron.cli import _parser


def test_parser_accepts_new_feature_commands() -> None:
    parser = _parser()
    routine = parser.parse_args([
        "routines", "create", "Morning", "--trigger", "daily",
        "--time", "08:00", "--steps-json",
        '[{"action":"notify","message":"hello"}]',
    ])
    assert routine.command == "routines"
    assert routine.routines_command == "create"
    assert routine.trigger == "daily"
    wake = parser.parse_args(["wake", "collect", "positive", "--count", "30"])
    assert wake.wake_command == "collect"
    calibration = parser.parse_args(["voice", "calibrate"])
    assert calibration.voice_command == "calibrate"
    service = parser.parse_args(["service", "install"])
    assert service.service_command == "install"
