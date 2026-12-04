import numpy as np
import pytest

from structgen.optimize.simp2d import element_stress_field


def test_uniform_strain_gives_constant_von_mises_stress():
    nelx, nely = 6, 3
    strain_x = 0.01
    nu = 0.3
    disp = np.zeros(2 * (nelx + 1) * (nely + 1))
    for j in range(nely + 1):
        for i in range(nelx + 1):
            node = j * (nelx + 1) + i
            disp[2 * node] = strain_x * i

    field = element_stress_field(np.ones((nely, nelx)), disp, nelx, nely, nu=nu)
    assert field.shape == (nely, nelx)
    sx = strain_x / (1.0 - nu ** 2)
    sy = nu * sx
    expected = np.sqrt(sx ** 2 - sx * sy + sy ** 2)
    assert np.allclose(field, expected)


def test_zero_displacement_gives_zero_stress():
    field = element_stress_field(np.ones((4, 8)), np.zeros(2 * 9 * 5), 8, 4)
    assert field.shape == (4, 8)
    assert np.all(field == 0.0)


def test_stress_field_rejects_wrong_shape():
    with pytest.raises(ValueError, match="密度场尺寸"):
        element_stress_field(np.ones((3, 5)), np.zeros(2 * 7 * 4), 4, 3)
