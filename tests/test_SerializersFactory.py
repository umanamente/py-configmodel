import unittest
from pathlib import Path

from mock_Serializer import MockSerializer

from configmodel.errors import ConfigSchemaError
from configmodel.SerializerIni import SerializerIni
from configmodel.SerializersFactory import SerializersFactory


class TestSerializersFactory(unittest.TestCase):

    def test_mock_serializer(self):
        """
        Test that SerializersFactory.get_serializer_by_filename() returns correct serializer
        given .mock extension
        """
        original = SerializersFactory.SUPPORTED_SERIALIZERS
        with MockSerializer.registration():
            serializer = SerializersFactory.get_serializer_by_filename("test.mock")
            self.assertIsInstance(serializer, MockSerializer)
            path = ["a", "b", "c"]
            self.assertIsNone(serializer.get_value(path))
            for value in (1, 2):
                serializer.set_value(path, value)
                self.assertEqual(serializer.get_value(path), value)
        self.assertIs(SerializersFactory.SUPPORTED_SERIALIZERS, original)
        self.assertNotIn(".mock", SerializersFactory.get_all_supported_extensions())

    def test_get_serializer_by_filename(self):
        """
        Test that SerializersFactory.get_serializer_by_filename() returns correct serializer
        """

        serializer = SerializersFactory.get_serializer_by_filename("test.ini")
        self.assertIsInstance(serializer, SerializerIni)
        self.assertIsInstance(
            SerializersFactory.get_serializer_by_filename(Path("test.INI")), SerializerIni
        )

    def test_unsupported_extension(self):
        """
        Test that SerializersFactory.get_serializer_by_filename() raises exception
        if extension is not supported
        """
        with self.assertRaises(ConfigSchemaError):
            SerializersFactory.get_serializer_by_filename("test.txt")


if __name__ == '__main__':
    unittest.main()
