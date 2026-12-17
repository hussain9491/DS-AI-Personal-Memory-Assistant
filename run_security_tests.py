import unittest
from tests import test_security

suite = unittest.TestLoader().loadTestsFromModule(test_security)
runner = unittest.TextTestRunner(verbosity=2)
result = runner.run(suite)
import sys
sys.exit(0 if result.wasSuccessful() else 1)
