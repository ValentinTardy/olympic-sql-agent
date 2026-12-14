from eval.grounding import numbers_in, ungrounded_numbers


def test_formats_de_nombres():
    assert numbers_in("135,571 et 33 981 et 25.9 ans, en 2016") == {135571.0, 33981.0, 25.9, 2016.0}


def test_chiffres_fondes():
    answer = "Les USA ont 2638 médailles, URS 1082 et GER 745."
    rows = [["USA", 2638], ["URS", 1082], ["GER", 745]]
    assert ungrounded_numbers(answer, "Top 3 pays ?", rows) == []


def test_chiffre_invente_detecte():
    # Cas réel (v3, Q10) : la requête ne renvoyait que le nom du sport.
    answer = "Le sport est l'athlétisme, avec plus de 10 000 participations."
    assert ungrounded_numbers(answer, "Quel sport ?", [["Athletics"]]) == [10000.0]


def test_chiffres_de_la_question_et_du_resultat_texte_acceptes():
    answer = "L'édition 2000 Summer, pour la France en 2016."
    assert ungrounded_numbers(answer, "Et en 2016 ?", [["2000 Summer"]]) == []
