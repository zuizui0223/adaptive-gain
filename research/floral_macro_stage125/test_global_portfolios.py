import unittest
import numpy as np,pandas as pd
from global_portfolios import profile,pair_test,supported
class TestPortfolios(unittest.TestCase):
    def test_local_family_conditioning(self):
        fam={"a":"f","b":"f","c":"g","d":"g"}
        st={"a":0,"b":1,"c":0,"d":1}
        r=profile({"a","c"},{"a","b","c","d"},fam,st,2)
        np.testing.assert_allclose(r,[.5,-.5])
    def test_family_is_not_trait_preference(self):
        fam={"a":"f","b":"f","c":"g","d":"g"}
        st={"a":0,"b":0,"c":1,"d":1}
        np.testing.assert_allclose(profile({"a","b"},set(fam),fam,st,2),[0,0])
    def test_too_few_host_species(self):
        self.assertFalse(supported({"a a","b b"}))
if __name__=="__main__":unittest.main()
