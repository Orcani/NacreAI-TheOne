from nacreai.config import Settings


def test_default_challenge_paths_target_student_csv_and_image_root(tmp_path) -> None:
    settings = Settings(data_dir=tmp_path)
    student_root = tmp_path / "raw" / "DataChallenge_Nacre" / "dataset_etudiants"

    assert settings.challenge_annotations_path == student_root / "dataset_nacre_train.csv"
    assert settings.challenge_images_path == student_root
    assert settings.max_image_pixels == 50_000_000
    assert settings.audit_images_path == tmp_path / "raw"

    student_root.mkdir(parents=True)
    assert settings.audit_images_path == student_root
