export type UiLanguage = "en" | "az" | "ru" | "tr";

export const UI_LANGUAGE_OPTIONS: { code: UiLanguage; label: string }[] = [
  { code: "en", label: "English" },
  { code: "az", label: "Azərbaycanca" },
  { code: "ru", label: "Русский" },
  { code: "tr", label: "Türkçe" },
];

export interface UiStrings {
  nav: {
    dashboard: string;
    preferences: string;
    profile: string;
    calendar: string;
    chat: string;
    insights: string;
    logout: string;
  };
  profilePage: {
    title: string;
    subtitle: string;
    photoTitle: string;
    photoDesc: string;
    uploadPhoto: string;
    removePhoto: string;
    displayName: string;
    saveName: string;
    themeTitle: string;
    themeDesc: string;
    moreThemesSoon: string;
    languageTitle: string;
    languageDesc: string;
    languageAiNote: string;
    passwordTitle: string;
    passwordDesc: string;
    currentPassword: string;
    newPassword: string;
    confirmPassword: string;
    updatePassword: string;
  };
}

const DICTIONARY: Record<UiLanguage, UiStrings> = {
  en: {
    nav: {
      dashboard: "Dashboard",
      preferences: "Preferences",
      profile: "Profile",
      calendar: "Calendar",
      chat: "Chat",
      insights: "Insights",
      logout: "Log out",
    },
    profilePage: {
      title: "Account & Profile",
      subtitle: "Manage your profile picture, website appearance, language, and password.",
      photoTitle: "Profile Picture & Name",
      photoDesc: "PNG, JPEG, GIF, or WebP up to 2 MB.",
      uploadPhoto: "Upload photo",
      removePhoto: "Remove photo",
      displayName: "Display name",
      saveName: "Save name",
      themeTitle: "Theme",
      themeDesc: "Choose how Tempo looks on this device and your account.",
      moreThemesSoon: "More themes coming soon",
      languageTitle: "Website Language",
      languageDesc: "Changes the website interface language only.",
      languageAiNote: "AI assistant language is configured separately in Preferences.",
      passwordTitle: "Change Password",
      passwordDesc: "Use at least 8 characters for a strong password.",
      currentPassword: "Current password",
      newPassword: "New password",
      confirmPassword: "Confirm new password",
      updatePassword: "Update password",
    },
  },
  az: {
    nav: {
      dashboard: "Əsas səhifə",
      preferences: "Tənzimləmələr",
      profile: "Profil",
      calendar: "Təqvim",
      chat: "Söhbət",
      insights: "Analitika",
      logout: "Çıxış",
    },
    profilePage: {
      title: "Hesab və Profil",
      subtitle: "Profil şəkli, saytın görünüşü, dili və şifrəni idarə edin.",
      photoTitle: "Profil şəkli və Ad",
      photoDesc: "2 MB-a qədər PNG, JPEG, GIF və ya WebP.",
      uploadPhoto: "Şəkil yüklə",
      removePhoto: "Şəkli sil",
      displayName: "Görünən ad",
      saveName: "Adı yadda saxla",
      themeTitle: "Tema",
      themeDesc: "Tempo saytının görünüşünü seçin.",
      moreThemesSoon: "Tezliklə daha çox tema əlavə olunacaq",
      languageTitle: "Sayt dili",
      languageDesc: "Yalnız veb-saytın interfeys dilini dəyişir.",
      languageAiNote: "AI köməkçisinin dili Tənzimləmələr bölməsində ayrıca seçilir.",
      passwordTitle: "Şifrəni dəyiş",
      passwordDesc: "Güclü şifrə üçün ən azı 8 simvol istifadə edin.",
      currentPassword: "Cari şifrə",
      newPassword: "Yeni şifrə",
      confirmPassword: "Yeni şifrəni təsdiqlə",
      updatePassword: "Şifrəni yenilə",
    },
  },
  ru: {
    nav: {
      dashboard: "Главная",
      preferences: "Настройки",
      profile: "Профиль",
      calendar: "Календарь",
      chat: "Чат",
      insights: "Аналитика",
      logout: "Выйти",
    },
    profilePage: {
      title: "Аккаунт и Профиль",
      subtitle: "Управляйте фото профиля, темой, языком сайта и паролем.",
      photoTitle: "Фото профиля и имя",
      photoDesc: "PNG, JPEG, GIF или WebP до 2 МБ.",
      uploadPhoto: "Загрузить фото",
      removePhoto: "Удалить фото",
      displayName: "Отображаемое имя",
      saveName: "Сохранить имя",
      themeTitle: "Тема",
      themeDesc: "Выберите оформление интерфейса Tempo.",
      moreThemesSoon: "Скоро появятся новые темы",
      languageTitle: "Язык сайта",
      languageDesc: "Меняет только язык интерфейса сайта.",
      languageAiNote: "Язык AI-ассистента настраивается отдельно в разделе «Настройки».",
      passwordTitle: "Смена пароля",
      passwordDesc: "Используйте не менее 8 символов.",
      currentPassword: "Текущий пароль",
      newPassword: "Новый пароль",
      confirmPassword: "Подтвердите новый пароль",
      updatePassword: "Обновить пароль",
    },
  },
  tr: {
    nav: {
      dashboard: "Panel",
      preferences: "Tercihler",
      profile: "Profil",
      calendar: "Takvim",
      chat: "Sohbet",
      insights: "İstatistik",
      logout: "Çıkış",
    },
    profilePage: {
      title: "Hesap ve Profil",
      subtitle: "Profil fotoğrafınızı, site temasını, dilini ve şifrenizi yönetin.",
      photoTitle: "Profil Fotoğrafı ve Ad",
      photoDesc: "En fazla 2 MB PNG, JPEG, GIF veya WebP.",
      uploadPhoto: "Fotoğraf yükle",
      removePhoto: "Fotoğrafı kaldır",
      displayName: "Görünen ad",
      saveName: "Adı kaydet",
      themeTitle: "Tema",
      themeDesc: "Tempo web sitesinin görünümünü seçin.",
      moreThemesSoon: "Yakında daha fazla tema eklenecek",
      languageTitle: "Site Dili",
      languageDesc: "Yalnızca web sitesi arayüz dilini değiştirir.",
      languageAiNote: "Yapay zeka dili Tercihler sayfasında ayrı olarak ayarlanır.",
      passwordTitle: "Şifre Değiştir",
      passwordDesc: "Güçlü bir şifre için en az 8 karakter kullanın.",
      currentPassword: "Mevcut şifre",
      newPassword: "Yeni şifre",
      confirmPassword: "Yeni şifreyi onayla",
      updatePassword: "Şifreyi güncelle",
    },
  },
};

export function getUiStrings(lang?: string | null): UiStrings {
  if (lang && lang in DICTIONARY) {
    return DICTIONARY[lang as UiLanguage];
  }
  return DICTIONARY.en;
}
