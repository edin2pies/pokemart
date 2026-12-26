document.documentElement.classList.add('js');

const menuButton = document.querySelector('.menu-toggle');
const navigation = document.querySelector('.site-nav');
if (menuButton && navigation) {
  const closeMenu = () => {
    menuButton.setAttribute('aria-expanded', 'false');
    navigation.classList.remove('is-open');
  };
  menuButton.addEventListener('click', () => {
    const open = menuButton.getAttribute('aria-expanded') !== 'true';
    menuButton.setAttribute('aria-expanded', String(open));
    navigation.classList.toggle('is-open', open);
  });
  document.addEventListener('keydown', (event) => {
    if (event.key === 'Escape' && navigation.classList.contains('is-open')) {
      closeMenu();
      menuButton.focus();
    }
  });
  window.matchMedia('(min-width: 761px)').addEventListener('change', closeMenu);
}

document.querySelectorAll('[data-artwork]').forEach((image) => {
  const frame = image.closest('.artwork');
  const showImage = () => frame.classList.add('has-image');
  const hideImage = () => { frame.classList.remove('has-image'); image.hidden = true; };
  image.addEventListener('load', showImage);
  image.addEventListener('error', hideImage);
  if (image.complete) image.naturalWidth ? showImage() : hideImage();
});

document.querySelectorAll('form[data-confirm]').forEach((form) => {
  form.addEventListener('submit', (event) => {
    if (!window.confirm(form.dataset.confirm)) event.preventDefault();
  });
});

const listingForm = document.querySelector('[data-listing-form]');
const pokemonData = document.querySelector('#pokemon-data');
if (listingForm && pokemonData) {
  const entries = JSON.parse(pokemonData.textContent);
  const select = listingForm.querySelector('[name="pokemon_name"]');
  const description = listingForm.querySelector('[name="description"]');
  let suggested = '';
  const suggestDescription = () => {
    const pokemon = entries.find((entry) => entry.name === select.value);
    if (!description.value || description.value === suggested) {
      suggested = pokemon?.description || '';
      description.value = suggested;
    }
  };
  select.addEventListener('change', suggestDescription);
  suggestDescription();
}
