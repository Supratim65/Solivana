// Doctor Cards Dropdown - same behavior as before
const doctorCards = document.querySelectorAll('.doctor-card');
doctorCards.forEach(card => {
  card.addEventListener('click', function(e){
    if(!e.target.classList.contains('book-btn') || e.target.classList.contains('book-session-btn')){
      doctorCards.forEach(c=>c.classList.remove('active'));
      card.classList.toggle('active');
    }
  });
  card.querySelector('.book-session-btn').addEventListener('click', function(e){
    e.stopPropagation();
    const bookOptions = card.querySelector('.book-options');
    bookOptions.classList.toggle('show');
  });
});
// Close all dropdowns when outside
document.addEventListener('click', function(e){
  if(!e.target.closest('.doctor-card')){
    doctorCards.forEach(c=>{
      c.classList.remove('active');
      c.querySelector('.book-options').classList.remove('show');
    });
  }
});


// Booking Modal Workflow
const bookingModal = document.getElementById('booking-modal');
const calendarStep = document.getElementById('booking-step-calendar');
const reasonStep = document.getElementById('booking-step-reason');
const paymentStep = document.getElementById('booking-step-payment');
const chatStep = document.getElementById('booking-step-chat');
const venueStep = document.getElementById('booking-step-venue');
const calendarDiv = document.getElementById('calendar');
const slotsDiv = document.getElementById('slots');

// Chat section elements
const chatMessages = document.getElementById('chat-messages');
const chatInput = document.getElementById('chat-input');
const sendChatBtn = document.getElementById('send-chat');
const chatDoctorName = document.getElementById('chat-doctor-name');

let bookedDoctor = '';
let selectedDay = '';
let selectedSlot = '';
let bookingType = 'online'; // 'online' or 'offline'

// Show/hide chamber (Pay on Chamber) option in payment
function toggleChamberBtn() {
  const chamberBtn = document.querySelector('.chamber-pay');
  if (bookingType === 'offline') {
    chamberBtn.style.display = "flex";
  } else {
    chamberBtn.style.display = "none";
  }
}

// Open modal on online/offline appointment click
document.querySelectorAll('.online-btn').forEach(btn => {
  btn.addEventListener('click', function(e){
    e.stopPropagation();
    bookedDoctor = btn.closest('.doctor-card').dataset.doctor;
    showBookingModal('online');
  });
});
document.querySelectorAll('.book-options .book-btn:not(.online-btn)').forEach(btn => {
  btn.addEventListener('click', function(e){
    e.stopPropagation();
    bookedDoctor = btn.closest('.doctor-card').dataset.doctor;
    showBookingModal('offline');
  });
});

function showBookingModal(type='online'){
  bookingType = type;
  bookingModal.classList.add('active');
  calendarStep.style.display='block';
  reasonStep.style.display='none';
  paymentStep.style.display='none';
  chatStep.style.display='none';
  venueStep.style.display='none';
  selectedDay = '';
  selectedSlot = '';
  populateCalendar();
  slotsDiv.innerHTML='';
  setTimeout(toggleChamberBtn, 200); // update chamber btn depending on type
}
document.querySelector('.close-modal').onclick = ()=> { bookingModal.classList.remove('active'); }

// Calendar (shows next 7 days)
function populateCalendar(){
  calendarDiv.innerHTML='';
  const days = [];
  const today = new Date();
  for(let i=0;i<7;i++){
    const d = new Date(); d.setDate(today.getDate() + i);
    days.push({ label: d.toLocaleDateString('en-IN', {weekday:'short', day:'numeric', month:'short'}), value: d.toISOString().split('T')[0] });
  }
  days.forEach(day=>{
    const btn = document.createElement('button');
    btn.className='calendar-day-btn';
    btn.textContent=day.label;
    btn.onclick = ()=>{
      document.querySelectorAll('.calendar-day-btn').forEach(b=>b.classList.remove('selected'));
      btn.classList.add('selected');
      selectedDay=day.value;
      populateSlots();
    };
    calendarDiv.appendChild(btn);
  });
}
// Demo slots
const demoSlots = ["10:00 AM","11:30 AM","2:00 PM","3:30 PM","5:00 PM"];
function populateSlots(){
  slotsDiv.innerHTML='';
  demoSlots.forEach(slot=>{
    const slotBtn = document.createElement('button');
    slotBtn.className='slot-btn';
    slotBtn.textContent=slot;
    slotBtn.onclick=()=>{
      document.querySelectorAll('.slot-btn').forEach(b=>b.classList.remove('selected'));
      slotBtn.classList.add('selected');
      selectedSlot=slot;
      // Go to Reason step
      setTimeout(()=>{
        calendarStep.style.display='none';
        reasonStep.style.display='block';
      },400);
    };
    slotsDiv.appendChild(slotBtn);
  });
}

// Reason step → Payment step
document.getElementById('reason-next-btn').onclick=function(){
  if(document.getElementById('reason-input').value.trim().length < 4){
    alert("Please provide a reason (at least a few words).");
    return;
  }
  reasonStep.style.display='none';
  paymentStep.style.display='block';
  toggleChamberBtn();
};

// Payment Methods
document.querySelector('.card-pay').onclick = function(){
  payComplete();
}
document.querySelector('.upi-pay').onclick = function(){
  payComplete();
}
document.querySelector('.chamber-pay').onclick = function(){
  paymentStep.style.display='none';
  // Venue confirmation for chamber pay, with collect token/call info
  venueStep.innerHTML = `
    <h3>Appointment Confirmed!</h3>
    <div class="venue-info">
      <strong>Collect your Token at Reception!</strong>
      <div>
        Venue: Mental Health & Wellness Center,<br>
        Room 207, ABC Block,<br>
        Main Campus
      </div>
      <br>
      <span style="color:#077;"><b>Please arrive 10 minutes prior to your slot.</b></span>
      <br><br>
      <span style="color:#067;">
        For 24/7 confidential support, call Tele-MANAS: <a href="tel:14416" style="color:#067;">14416</a>
      </span>
    </div>
  `;
  venueStep.style.display = "block";
}

// Card/UPI → Chat or normal venue confirmation
function payComplete() {
  paymentStep.style.display='none';
  if(bookingType === 'online'){
    chatStep.style.display='block';
    chatInput.disabled = false;
    sendChatBtn.disabled = false;
    chatMessages.innerHTML = ""; // Clear chat
    chatDoctorName.textContent = bookedDoctor;
    setTimeout(() => {
      addChatMsg("doctor", `Hello, I am Dr. ${bookedDoctor}. How can I assist you today?`);
    }, 600);
  } else {
    venueStep.innerHTML = `
      <h3>Appointment Confirmed!</h3>
      <div class="venue-info">
        <strong>Venue:</strong>
        <div>Mental Health & Wellness Center,<br>Room 207, ABC Block,<br>Main Campus</div>
        <br>
        <span style="color:#077;">Please arrive 10 minutes prior to your slot.</span>
      </div>
    `;
    venueStep.style.display = 'block';
  }
}

// Chat logic
function addChatMsg(sender, text) {
  const msgDiv = document.createElement('div');
  msgDiv.className = `chat-msg ${sender}`;
  msgDiv.textContent = text;
  chatMessages.appendChild(msgDiv);
  chatMessages.scrollTop = chatMessages.scrollHeight;
}
sendChatBtn.onclick = function(){
  if(!chatInput.value.trim()) return;
  addChatMsg("user", chatInput.value);
  // (Demo) Auto-Doctor reply after 1.2s
  setTimeout(()=>{
    addChatMsg("doctor","Thank you for your message. I will respond shortly.");
  },1200);
  chatInput.value = '';
};
chatInput && chatInput.addEventListener('keydown', function(e){
  if(e.key==="Enter") sendChatBtn.click();
});
