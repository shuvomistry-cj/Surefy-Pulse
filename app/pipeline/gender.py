class GenderInferenceError(RuntimeError):
    pass


def _clean_name(value: str) -> str:
    return str(value or "").strip().split()[0].strip(".,:;()[]{}\"'")


def _normalize_prediction(value) -> str:
    text = str(value or "").strip().casefold().replace("-", "_").replace(" ", "_")
    if text in {"female", "f", "mostly_female"}:
        return "FEMALE"
    if text in {"male", "m", "mostly_male"}:
        return "MALE"
    if text in {"other", "nonbinary", "non_binary"}:
        return "OTHER"
    return "UNKNOWN"


def _predict_with_naampy(first_names: list[str]) -> list[str]:
    try:
        from naampy import predict_fn_gender

        predictions = predict_fn_gender(first_names)
        return [_normalize_prediction(value) for value in predictions["pred_gender"]]
    except Exception as exc:
        raise GenderInferenceError("naampy gender inference is unavailable") from exc


def _predict_with_gender_guesser(first_names: list[str]) -> list[str]:
    try:
        import gender_guesser.detector as gender
    except Exception as exc:
        raise GenderInferenceError("gender-guesser gender inference is unavailable") from exc

    detector = gender.Detector(case_sensitive=False)
    return [_normalize_prediction(detector.get_gender(_clean_name(name))) for name in first_names]


def predict_genders(first_names: list[str]) -> list[str]:
    names = [_clean_name(name) for name in first_names]
    if not names:
        return []
    predictions = ["UNKNOWN"] * len(names)

    for predictor in (_predict_with_naampy, _predict_with_gender_guesser):
        missing_positions = [position for position, gender in enumerate(predictions) if gender == "UNKNOWN" and names[position]]
        if not missing_positions:
            break
        try:
            fallback = predictor([names[position] for position in missing_positions])
        except GenderInferenceError:
            continue
        for position, gender in zip(missing_positions, fallback):
            normalized = _normalize_prediction(gender)
            if normalized != "UNKNOWN":
                predictions[position] = normalized

    return predictions
