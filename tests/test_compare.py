from eval.compare import results_match


def test_meme_resultat():
    assert results_match([[52]], [[52]])


def test_ordre_des_lignes_ignore():
    assert results_match([["URS", 1082], ["USA", 2638]], [["USA", 2638], ["URS", 1082]])


def test_colonnes_en_plus_acceptees():
    assert results_match([["USA", "United States", 2638]], [["USA", 2638]])


def test_arrondi_et_casse():
    assert results_match([[25.93, "BARCELONA "]], [[25.9, "Barcelona"]])


def test_mauvaise_valeur():
    assert not results_match([[499]], [[500]])


def test_nombre_de_lignes_different():
    assert not results_match([["USA", 2638]], [["USA", 2638], ["URS", 1082]])


def test_pas_de_resultat():
    assert not results_match(None, [[1]])


def test_une_ligne_agent_ne_compte_qu_une_fois():
    assert not results_match([["FRA", 1], ["USA", 2]], [["FRA", 1], ["FRA", 1]])
