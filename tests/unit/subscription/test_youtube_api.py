"""
測試 YouTube API Client - OAuth 認證邏輯
"""

import pickle
from pathlib import Path
from datetime import datetime, timedelta
from unittest.mock import patch, Mock, MagicMock, PropertyMock

import sys
sys.path.insert(0, str(Path(__file__).parent.parent.parent / 'src'))

from modules.subscription.youtube_api import YouTubeAPIClient


def create_mock_credentials(valid=True, expired=False, has_refresh_token=False):
    """創建一個模擬的 Credentials 對象"""
    mock_creds = Mock()
    
    # 使用 PropertyMock 來模擬屬性
    type(mock_creds).valid = PropertyMock(return_value=valid)
    type(mock_creds).expired = PropertyMock(return_value=expired)
    type(mock_creds).refresh_token = PropertyMock(return_value="token_123" if has_refresh_token else None)
    
    # 添加 expiry 屬性（datetime 對象）
    if expired:
        type(mock_creds).expiry = PropertyMock(return_value=datetime.now() - timedelta(hours=1))
    else:
        type(mock_creds).expiry = PropertyMock(return_value=datetime.now() + timedelta(hours=1))
    
    # 添加 token 屬性
    type(mock_creds).token = PropertyMock(return_value="access_token_123")
    
    return mock_creds


def test_load_existing_valid_token():
    """測試載入已存在且有效的 Token"""
    mock_creds = create_mock_credentials(valid=True, expired=False)
    
    # Mock Path 對象
    mock_token_path = Mock()
    mock_token_path.exists.return_value = True
    
    with patch('modules.subscription.youtube_api.Path') as mock_path_class:
        mock_path_class.return_value = mock_token_path
        
        with patch('builtins.open', create=True):
            with patch('pickle.load', return_value=mock_creds):
                with patch('modules.subscription.youtube_api.build') as mock_build:
                    mock_build.return_value = Mock()
                    
                    client = YouTubeAPIClient()
                    result = client.authenticate()
                    
                    assert result == True
                    assert client.credentials == mock_creds
                    assert client.youtube is not None


def test_load_expired_token_with_refresh():
    """測試載入過期但可刷新的 Token"""
    mock_creds = create_mock_credentials(valid=False, expired=True, has_refresh_token=True)
    
    # Mock refresh 方法
    valid_prop = PropertyMock(return_value=False)
    type(mock_creds).valid = valid_prop
    
    def mock_refresh(request):
        valid_prop.return_value = True
    
    mock_creds.refresh = mock_refresh
    
    # Mock Path 對象
    mock_token_path = Mock()
    mock_token_path.exists.return_value = True
    mock_token_path.parent.mkdir = Mock()
    
    with patch('modules.subscription.youtube_api.Path') as mock_path_class:
        mock_path_class.return_value = mock_token_path
        
        with patch('builtins.open', create=True):
            with patch('pickle.load', return_value=mock_creds):
                with patch('pickle.dump'):
                    with patch('modules.subscription.youtube_api.build') as mock_build:
                        mock_build.return_value = Mock()
                        
                        client = YouTubeAPIClient()
                        result = client.authenticate()
                        
                        assert result == True
                        assert mock_creds.valid == True


def test_credentials_file_not_exists():
    """測試憑證文件不存在"""
    with patch('pathlib.Path.exists', return_value=False):
        client = YouTubeAPIClient()
        result = client.authenticate()
        
        assert result == False
        assert client.credentials is None


def test_token_file_not_exists_but_credentials_exists():
    """測試 Token 不存在但憑證文件存在"""
    mock_flow = Mock()
    mock_creds = create_mock_credentials(valid=True, expired=False)
    mock_flow.run_local_server.return_value = mock_creds
    
    # Mock Path 對象
    mock_token_path = Mock()
    mock_token_path.exists.return_value = False
    mock_token_path.parent.mkdir = Mock()
    
    mock_creds_path = Mock()
    mock_creds_path.exists.return_value = True
    
    with patch('modules.subscription.youtube_api.Path') as mock_path_class:
        def path_side_effect(path_str):
            if 'token.pickle' in str(path_str):
                return mock_token_path
            elif 'credentials.json' in str(path_str):
                return mock_creds_path
            return Mock(exists=Mock(return_value=False))
        
        mock_path_class.side_effect = path_side_effect
        
        with patch('builtins.open', create=True):
            with patch('pickle.dump'):
                with patch('google_auth_oauthlib.flow.InstalledAppFlow.from_client_secrets_file', return_value=mock_flow):
                    with patch('modules.subscription.youtube_api.build') as mock_build:
                        mock_build.return_value = Mock()
                        
                        client = YouTubeAPIClient()
                        result = client.authenticate()
                        
                        assert result == True
                        assert client.credentials == mock_creds


def test_oauth_flow_fails():
    """測試 OAuth 流程失敗"""
    # Mock Path 對象
    mock_token_path = Mock()
    mock_token_path.exists.return_value = False
    
    mock_creds_path = Mock()
    mock_creds_path.exists.return_value = True
    
    with patch('modules.subscription.youtube_api.Path') as mock_path_class:
        def path_side_effect(path_str):
            if 'token.pickle' in str(path_str):
                return mock_token_path
            elif 'credentials.json' in str(path_str):
                return mock_creds_path
            return Mock(exists=Mock(return_value=False))
        
        mock_path_class.side_effect = path_side_effect
        
        with patch('google_auth_oauthlib.flow.InstalledAppFlow.from_client_secrets_file', side_effect=Exception("OAuth failed")):
            client = YouTubeAPIClient()
            result = client.authenticate()
            
            assert result == False
            assert client.credentials is None


def test_build_service_fails():
    """測試建立 API 服務失敗"""
    mock_creds = create_mock_credentials(valid=True, expired=False)
    
    # Mock Path 對象
    mock_token_path = Mock()
    mock_token_path.exists.return_value = True
    
    with patch('modules.subscription.youtube_api.Path') as mock_path_class:
        mock_path_class.return_value = mock_token_path
        
        with patch('builtins.open', create=True):
            with patch('pickle.load', return_value=mock_creds):
                with patch('modules.subscription.youtube_api.build', side_effect=Exception("Build failed")):
                    client = YouTubeAPIClient()
                    result = client.authenticate()
                    
                    assert result == False


def test_get_subscriptions_without_auth():
    """測試未認證時獲取訂閱"""
    client = YouTubeAPIClient()
    # 未認證，youtube 為 None
    
    subscriptions = client.get_subscriptions()
    
    assert subscriptions == []


def test_get_channel_details_without_auth():
    """測試未認證時獲取頻道詳情"""
    client = YouTubeAPIClient()
    # 未認證，youtube 為 None
    
    result = client.get_channel_details("UC123456")
    
    assert result is None


if __name__ == '__main__':
    print("=" * 60)
    print("測試 YouTube API Client")
    print("=" * 60)
    
    tests = [
        ("載入有效 Token", test_load_existing_valid_token),
        ("載入過期 Token 並刷新", test_load_expired_token_with_refresh),
        ("憑證文件不存在", test_credentials_file_not_exists),
        ("Token 不存在但憑證存在", test_token_file_not_exists_but_credentials_exists),
        ("OAuth 流程失敗", test_oauth_flow_fails),
        ("建立服務失敗", test_build_service_fails),
        ("未認證獲取訂閱", test_get_subscriptions_without_auth),
        ("未認證獲取頻道詳情", test_get_channel_details_without_auth),
    ]
    
    passed = 0
    failed = 0
    
    for name, test_func in tests:
        try:
            test_func()
            print(f"✓ {name}")
            passed += 1
        except AssertionError as e:
            print(f"✗ {name}: {e}")
            failed += 1
        except Exception as e:
            print(f"✗ {name}: {e}")
            failed += 1
    
    print("=" * 60)
    print(f"測試結果: {passed} 通過, {failed} 失敗")
    print("=" * 60)
