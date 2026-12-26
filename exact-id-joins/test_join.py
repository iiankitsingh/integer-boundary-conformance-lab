import unittest
from join_study import fixture,oracle,pairs,ENGINES,FIXTURES
from audit import cross
class Controls(unittest.TestCase):
    def test_exact_small(self):
        l,r=fixture("small");self.assertEqual(len(oracle(l,r)),9)
    def test_duplicate_cartesian(self):
        l=[("a",1),("b",1)];r=[("c",1),("d",1)]
        self.assertEqual(oracle(l,r),{("a","c"),("a","d"),("b","c"),("b","d")})
    def test_null_semantics(self):
        l,r=fixture("small");self.assertEqual(len(oracle(l,r,True))-len(oracle(l,r)),6)
    def test_2p53_loss(self):
        l,r=fixture("positive_2p53");self.assertEqual(len(oracle(l,r,False,True)-oracle(l,r)),4)
    def test_signed_endpoint_loss(self):
        for name in ("int64_upper","int64_lower"):
            l,r=fixture(name);self.assertEqual(len(oracle(l,r,False,True)),100);self.assertEqual(len(oracle(l,r)),9)
    def test_cross_engine_typed(self):
        for engine in ENGINES:
            for name in FIXTURES:
                l,r=fixture(name);actual,types=pairs(engine,l,r,"nonnull","int64")
                self.assertEqual(actual,oracle(l,r))
                self.assertTrue(all(x.lower() in ("int64","bigint") for x in types))
    def test_independent_small_exhaustive(self):
        import itertools
        keys=[None,0,2**53,2**53+1]
        for x in itertools.product(keys,repeat=2):
            for y in itertools.product(keys,repeat=2):
                l=[("a",x[0]),("b",x[1])];r=[("c",y[0]),("d",y[1])]
                for ns in (False,True):
                    for floating in (False,True):
                        self.assertEqual([list(p) for p in sorted(oracle(l,r,ns,floating))],cross(l,r,floating,ns))
if __name__=="__main__":unittest.main()
