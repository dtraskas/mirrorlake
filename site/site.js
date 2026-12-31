const theme = document.querySelector('#theme');
theme.hidden = false;
theme.addEventListener('click', () => {
  const light = document.documentElement.classList.toggle('light');
  theme.setAttribute('aria-label', light ? 'Switch to dark theme' : 'Switch to light theme');
});

if (navigator.clipboard) {
  for (const button of document.querySelectorAll('.code button')) {
    button.hidden = false;
    button.setAttribute('aria-live', 'polite');
    button.addEventListener('click', async () => {
      const code = button.closest('.code').querySelector('code');
      try {
        await navigator.clipboard.writeText(code.textContent);
        button.textContent = 'Copied!';
      } catch {
        window.getSelection().selectAllChildren(code);
        button.textContent = 'Selected';
      }
      setTimeout(() => { button.textContent = 'Copy'; }, 2000);
    });
  }
}
