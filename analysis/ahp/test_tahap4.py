import unittest
import numpy as np
import tahap4 as ahp


class AHPTests(unittest.TestCase):
    def test_direction(self):
        for text, value in [('Jarak pusat aktivitas jauh lebih penting (5)', 5),
                            ('Jarak pusat aktivitas sedikit lebih penting (3)', 3),
                            ('Keduanya sama penting (1)', 1),
                            ('Kepadatan penduduk sedikit lebih penting (3)', 1/3),
                            ('Kepadatan penduduk jauh lebih penting (5)', 1/5)]:
            self.assertEqual(ahp.score(text, 0, 1), value)
        for invalid in ['', 'Aksesibilitas jalan jauh lebih penting (5)']:
            with self.assertRaises(ValueError):
                ahp.score(invalid, 0, 1)

    def test_consistent_matrix(self):
        w = np.arange(1., 6.)
        a = w[:, None] / w
        result = ahp.measure(a)
        np.testing.assert_allclose(result['weights'], w / w.sum())
        self.assertAlmostEqual(result['lambda_max'], 5.)
        self.assertAlmostEqual(result['cr'], 0.)

    def test_reject_invalid_records_without_echoing_identity(self):
        import csv
        import io
        source = ahp.SOURCE.read_text(encoding='utf-8-sig')
        for col, replacement in [(1, 'Tidak'), (2, ' '), (2, None), (0, 'invalid'), (0, None), (6, '')]:
            rows = list(csv.reader(io.StringIO(source)))
            rows[2][col] = rows[1][col] if replacement is None else replacement
            stream = io.StringIO(newline='')
            csv.writer(stream).writerows(rows)
            with self.assertRaises(ValueError) as caught:
                ahp.analyze(stream.getvalue().encode())
            self.assertFalse(any(row[2].strip().casefold() in str(caught.exception).casefold()
                                 for row in rows[1:] if row[2].strip()))

    def test_snapshot(self):
        report = ahp.analyze(ahp.SOURCE.read_bytes())
        models = report['models']
        self.assertEqual(list(models), ['N1', 'N2', 'N3', 'N4', 'group'])
        np.testing.assert_allclose([m['cr'] for m in models.values()],
                                   [.250065, .173174, .680599, .274030, .091319], rtol=0, atol=5e-7)
        for m in models.values():
            a, w = np.array(m['matrix']), np.array(m['weights'])
            np.testing.assert_allclose(a * a.T, 1.)
            np.testing.assert_array_equal(a.diagonal(), np.ones(5))
            np.testing.assert_allclose(a @ w, m['lambda_max'] * w)
            self.assertAlmostEqual(w.sum(), 1.)
        np.testing.assert_allclose(np.prod([models[k]['matrix'] for k in ('N1','N2','N3','N4')], axis=0)**.25,
                                   models['group']['matrix'])


if __name__ == '__main__':
    unittest.main()
